from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.moderation_intelligence import intelligence_service
from app.models import Chat, EntityAccessGrant, PremiumTrialGrant
from app.moderation_v2.url_safety import url_safety_service


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@dataclass(slots=True)
class TrialResult:
    granted: bool
    expires_at: Any
    trial_kind: str


async def grant_trial_once(
    session: AsyncSession,
    *,
    entity_type: str,
    entity_id: int,
    days: int,
    trial_kind: str,
    plan: str,
) -> TrialResult:
    """Grant a one-time Premium trial without shortening existing access.

    The durable PremiumTrialGrant row is the source of truth for whether the
    trial has already been consumed.  Repeated /start and chat re-adds are
    therefore idempotent.
    """
    if entity_type not in {"user", "chat"}:
        raise ValueError("entity_type должен быть user или chat")
    if not (1 <= int(days) <= 90):
        raise ValueError("Некорректная длительность пробного периода")

    existing = await session.scalar(
        select(PremiumTrialGrant).where(
            PremiumTrialGrant.entity_type == entity_type,
            PremiumTrialGrant.entity_id == int(entity_id),
            PremiumTrialGrant.trial_kind == trial_kind,
        )
    )
    if existing is not None:
        return TrialResult(False, as_utc(existing.premium_until), trial_kind)

    now = utcnow()
    expires = now + timedelta(days=int(days))
    trial = PremiumTrialGrant(
        entity_type=entity_type,
        entity_id=int(entity_id),
        trial_kind=trial_kind,
        duration_days=int(days),
        premium_until=expires,
    )
    try:
        async with session.begin_nested():
            session.add(trial)
            await session.flush()
    except IntegrityError:
        existing = await session.scalar(
            select(PremiumTrialGrant).where(
                PremiumTrialGrant.entity_type == entity_type,
                PremiumTrialGrant.entity_id == int(entity_id),
                PremiumTrialGrant.trial_kind == trial_kind,
            )
        )
        if existing is None:
            raise
        return TrialResult(False, as_utc(existing.premium_until), trial_kind)

    grant = await session.scalar(
        select(EntityAccessGrant).where(
            EntityAccessGrant.entity_type == entity_type,
            EntityAccessGrant.entity_id == int(entity_id),
        )
    )
    if grant is None:
        grant = EntityAccessGrant(
            entity_type=entity_type,
            entity_id=int(entity_id),
            granted_by=0,
            premium_until=expires,
            premium_plan=plan,
            is_lifetime=False,
            note=f"Одноразовый пробный период: {trial_kind}",
        )
        session.add(grant)
    elif not grant.is_lifetime:
        current = as_utc(grant.premium_until)
        # Trial starts now, but never shortens or unnecessarily extends an
        # already longer paid/admin grant.
        if current is None or current < expires:
            grant.premium_until = expires
            grant.premium_plan = plan
            grant.granted_by = 0
            grant.note = f"Одноразовый пробный период: {trial_kind}"

    if entity_type == "chat":
        chat = await session.get(Chat, int(entity_id))
        if chat is not None:
            current_chat = as_utc(chat.premium_until)
            if current_chat is None or current_chat < expires:
                chat.premium_until = expires
                chat.premium_plan = plan

    await session.flush()
    return TrialResult(True, expires, trial_kind)


@dataclass(slots=True)
class GuestAnalysis:
    score: int
    label: str
    reasons: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)


_AD_RE = re.compile(r"(?i)\b(?:купи|покупай|продам|скидк\w*|акци\w*|переходи|подписывайся|пиши\s+в\s+лс|заходи)\b")
_FINANCE_RE = re.compile(r"(?i)\b(?:крипт\w*|инвест\w*|доход|заработ\w*|депозит|wallet|кошел[её]к|usdt|ton)\b")
_SCAM_RE = re.compile(r"(?i)\b(?:гарантир\w*|без\s+риска|удво\w*|выиграл\w*|заберите\s+подарок|подтвердите\s+аккаунт|срочно\s+оплат)\b")
_CTA_RE = re.compile(r"(?i)\b(?:перейди|переходи|жми|кликай|напиши|пиши|вступай|регистрируйся)\b")


async def analyze_guest_text(text: str) -> GuestAnalysis:
    """Side-effect-free demo analysis using AniGuard's real detectors."""
    value = (text or "").strip()[:4000]
    if not value:
        return GuestAnalysis(0, "нечего анализировать", ["сообщение не содержит текста"])

    intelligence = await intelligence_service.analyze(value)
    url_risk = await url_safety_service.analyze_async(value, resolve_redirects=False)

    score = max(float(intelligence.score) * 100.0, float(url_risk.score))
    reasons: list[str] = list(intelligence.reasons) + list(url_risk.reasons)

    has_ad = bool(_AD_RE.search(value))
    has_finance = bool(_FINANCE_RE.search(value))
    has_scam = bool(_SCAM_RE.search(value))
    has_cta = bool(_CTA_RE.search(value))
    has_url = bool(url_risk.domains or intelligence.domains)

    if has_ad:
        score += 16
        reasons.append("рекламная формулировка")
    if has_finance:
        score += 17
        reasons.append("финансовое или криптовалютное предложение")
    if has_scam:
        score += 28
        reasons.append("формулировка похожа на мошеннический оффер")
    if has_cta and has_url:
        score += 18
        reasons.append("призыв перейти по внешней ссылке")
    elif has_url:
        score += 8
        reasons.append("сообщение содержит внешний адрес")

    letters = [c for c in value if c.isalpha()]
    if len(letters) >= 12:
        caps = sum(1 for c in letters if c.isupper()) / len(letters)
        if caps >= 0.70:
            score += 8
            reasons.append("избыточное использование заглавных букв")

    score_i = max(0, min(100, int(round(score))))
    if score_i >= 80:
        label = "высокая вероятность нарушения"
    elif score_i >= 55:
        label = "вероятное нарушение"
    elif score_i >= 30:
        label = "есть подозрительные признаки"
    else:
        label = "явных признаков нарушения мало"

    domains = sorted(set(url_risk.domains) | set(intelligence.domains))
    reasons = list(dict.fromkeys(r for r in reasons if r))[:6]
    if not reasons:
        reasons = ["сильные сигналы спама, фишинга или токсичности не обнаружены"]
    return GuestAnalysis(score_i, label, reasons, domains[:5])
