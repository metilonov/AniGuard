from __future__ import annotations

import math
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.moderation_intelligence import IntelligenceResult
from app.moderation_v2.models import ModerationRiskEvent
from app.moderation_v2.url_safety import url_safety_service
from .models import ModerationFilterMetricV40, ModerationPolicyV40, ModerationProfileV40, utcnow


@dataclass(slots=True)
class RiskDecisionV40:
    score: float
    action: str
    reasons: list[str] = field(default_factory=list)
    factors: dict[str, float] = field(default_factory=dict)
    mute_seconds: int = 0
    shadow_only: bool = False
    trust_score: float = 70.0
    protection_level: str = "обычный"

    @property
    def blocks_message(self) -> bool:
        return (not self.shadow_only) and self.action in {"delete", "mute", "quarantine", "ban"}


PROTECTION_MULTIPLIER = {
    "обычный": 1.0,
    "усиленный": 1.15,
    "максимальный": 1.32,
    "осада": 1.48,
}

DEFAULT_LADDER = [
    {"violations": 1, "action": "warn", "seconds": 0},
    {"violations": 2, "action": "delete", "seconds": 0},
    {"violations": 3, "action": "mute", "seconds": 1800},
    {"violations": 4, "action": "mute", "seconds": 21600},
    {"violations": 5, "action": "mute", "seconds": 86400},
    {"violations": 6, "action": "ban", "seconds": 0},
]

# Контекстная память хранится и в БД, и коротко в памяти процесса для быстрого анализа.
_CONTEXT: dict[tuple[int, int], deque[str]] = defaultdict(lambda: deque(maxlen=8))

OBFUSCATION_MAP = str.maketrans({
    "0": "о", "1": "и", "3": "з", "4": "ч", "5": "с", "6": "б", "8": "в",
    "@": "а", "$": "с", "!": "и", "|": "и",
    "a": "а", "c": "с", "e": "е", "k": "к", "m": "м", "o": "о", "p": "р", "t": "т", "x": "х", "y": "у",
})

HIDDEN_AD_PATTERNS = (
    r"\bпиши\s+(?:мне\s+)?в\s+лс\b",
    r"\bдоход\s+без\s+вложений\b",
    r"\bищу\s+(?:людей|партн[её]ров|сотрудников)\b",
    r"\bзаработ(?:ок|ать)\s+(?:из\s+дома|онлайн|в\s+интернете)\b",
    r"\bбыстр(?:ый|о)\s+заработ\w*\b",
)

BULLY_PATTERNS = (
    r"\bты\s+(?:никому\s+не\s+нужен|ничтожество|тупой|тупая|мерзкий|мерзкая)\b",
    r"\bзаткнись\b",
    r"\bвали\s+отсюда\b",
)

CONFLICT_MARKERS = ("идиот", "дурак", "заткнись", "ненавижу", "убирайся", "сдохни", "пошёл", "пошла")


async def _policy(session: AsyncSession, chat_id: int, settings: dict[str, Any]) -> ModerationPolicyV40:
    row = await session.scalar(select(ModerationPolicyV40).where(ModerationPolicyV40.chat_id == chat_id))
    if row is None:
        row = ModerationPolicyV40(
            chat_id=chat_id,
            protection_level=str(settings.get("moderation_protection_level", "обычный")),
            shadow_mode=bool(settings.get("moderation_shadow_mode", False)),
            adaptive_enabled=bool(settings.get("moderation_adaptive_enabled", True)),
            newcomer_hours=int(settings.get("moderation_newcomer_hours", 24)),
            punishment_ladder=list(settings.get("moderation_punishment_ladder") or DEFAULT_LADDER),
            thresholds={
                "предупреждение": float(settings.get("risk_warn_threshold", 35)),
                "удаление": float(settings.get("risk_delete_threshold", 55)),
                "ограничение": float(settings.get("risk_mute_threshold", 75)),
                "карантин": float(settings.get("risk_quarantine_threshold", 90)),
            },
        )
        session.add(row)
        await session.flush()
    return row


async def _profile(session: AsyncSession, chat_id: int, user_id: int, *, newcomer: bool, newcomer_hours: int) -> ModerationProfileV40:
    row = await session.scalar(select(ModerationProfileV40).where(ModerationProfileV40.chat_id == chat_id, ModerationProfileV40.user_id == user_id))
    if row is None:
        row = ModerationProfileV40(
            chat_id=chat_id,
            user_id=user_id,
            trust_score=58.0 if newcomer else 70.0,
            newcomer_until=utcnow() + timedelta(hours=max(1, newcomer_hours)) if newcomer else None,
            context_memory=[],
        )
        session.add(row)
        await session.flush()
    # Затухание старых нарушений: риск теряет вес с течением времени.
    if row.last_violation_at:
        elapsed_days = max(0.0, (utcnow() - row.last_violation_at).total_seconds() / 86400.0)
        if elapsed_days >= 1:
            decay = 0.92 ** elapsed_days
            row.risk_score = max(0.0, row.risk_score * decay)
            row.trust_score = min(95.0, row.trust_score + min(8.0, elapsed_days * 0.35))
    row.last_seen_at = utcnow()
    return row


def _normalize_obfuscation(text: str) -> str:
    normalized = (text or "").casefold().translate(OBFUSCATION_MAP)
    normalized = re.sub(r"[\s._\-~`'\"*]+", "", normalized)
    normalized = re.sub(r"(.)\1{3,}", r"\1\1", normalized)
    return normalized


def _context_risk(chat_id: int, user_id: int, text: str) -> tuple[float, list[str]]:
    bucket = _CONTEXT[(chat_id, user_id)]
    current = " ".join((text or "").casefold().split())[:700]
    if current:
        bucket.append(current)
    joined = " ".join(bucket)
    score = 0.0
    reasons: list[str] = []
    conflict_hits = sum(joined.count(marker) for marker in CONFLICT_MARKERS)
    if conflict_hits >= 3:
        score += min(20.0, 5.0 + conflict_hits * 2.5)
        reasons.append("агрессия усиливается в серии сообщений")
    if len(bucket) >= 4 and len(set(bucket)) <= max(1, len(bucket) // 2):
        score += 12.0
        reasons.append("повторяющийся контент в серии сообщений")
    return score, reasons


def _hidden_ad_risk(text: str) -> tuple[float, list[str]]:
    hits = sum(1 for pattern in HIDDEN_AD_PATTERNS if re.search(pattern, text or "", re.I))
    if not hits:
        return 0.0, []
    return min(28.0, 12.0 + hits * 8.0), ["обнаружена скрытая рекламная формулировка"]


def _bullying_risk(text: str) -> tuple[float, list[str]]:
    hits = sum(1 for pattern in BULLY_PATTERNS if re.search(pattern, text or "", re.I))
    if not hits:
        return 0.0, []
    return min(30.0, 16.0 + hits * 7.0), ["обнаружены признаки направленной травли"]


def _bot_behavior(signals: dict[str, bool | int | float], profile: ModerationProfileV40) -> float:
    score = 0.0
    if signals.get("newcomer_link"):
        score += 0.28
    if signals.get("duplicate"):
        score += 0.18
    if signals.get("flood"):
        score += 0.22
    if signals.get("coordinated"):
        score += 0.32
    if signals.get("mass_mentions"):
        score += 0.16
    if profile.clean_messages >= 50:
        score *= 0.65
    return min(1.0, score)


def _action_from_score(score: float, thresholds: dict[str, float]) -> str:
    if score >= float(thresholds.get("карантин", 90)):
        return "quarantine"
    if score >= float(thresholds.get("ограничение", 75)):
        return "mute"
    if score >= float(thresholds.get("удаление", 55)):
        return "delete"
    if score >= float(thresholds.get("предупреждение", 35)):
        return "warn"
    return "allow"


def _ladder_action(profile: ModerationProfileV40, policy: ModerationPolicyV40, base_action: str) -> tuple[str, int]:
    if base_action == "allow":
        return base_action, 0
    ladder = list(policy.punishment_ladder or DEFAULT_LADDER)
    planned = None
    for row in ladder:
        if profile.violations + 1 >= int(row.get("violations", 1)):
            planned = row
    if not planned:
        return base_action, 0
    severity = {"allow": 0, "warn": 1, "delete": 2, "mute": 3, "quarantine": 4, "ban": 5}
    action = str(planned.get("action", base_action))
    if severity.get(action, 0) < severity.get(base_action, 0):
        action = base_action
    return action, int(planned.get("seconds", 0))


async def _metric(session: AsyncSession, chat_id: int, key: str, score: float) -> None:
    row = await session.scalar(select(ModerationFilterMetricV40).where(ModerationFilterMetricV40.chat_id == chat_id, ModerationFilterMetricV40.filter_key == key))
    if row is None:
        row = ModerationFilterMetricV40(chat_id=chat_id, filter_key=key)
        session.add(row)
        await session.flush()
    old_count = max(0, row.triggers)
    row.triggers += 1
    row.avg_score = ((row.avg_score * old_count) + score) / max(1, row.triggers)


class ModerationEngineV40:
    async def evaluate(
        self,
        session: AsyncSession,
        *,
        chat_id: int,
        user_id: int,
        message_id: int | None,
        text: str,
        intelligence: IntelligenceResult | None,
        signals: dict[str, bool | int | float],
        settings: dict[str, Any],
    ) -> RiskDecisionV40:
        policy = await _policy(session, chat_id, settings)
        newcomer = bool(signals.get("newcomer"))
        profile = await _profile(session, chat_id, user_id, newcomer=newcomer, newcomer_hours=policy.newcomer_hours)
        factors: dict[str, float] = {}
        reasons: list[str] = []

        context_score, context_reasons = _context_risk(chat_id, user_id, text)
        if context_score:
            factors["контекст"] = context_score
            reasons += context_reasons

        ad_score, ad_reasons = _hidden_ad_risk(text)
        if ad_score:
            factors["скрытая реклама"] = ad_score
            reasons += ad_reasons

        bullying_score, bullying_reasons = _bullying_risk(text)
        if bullying_score:
            factors["травля"] = bullying_score
            reasons += bullying_reasons

        if intelligence is not None:
            if intelligence.toxicity:
                factors["токсичность"] = min(30.0, intelligence.toxicity * 30.0)
            if intelligence.semantic_spam:
                factors["смысловой спам"] = min(28.0, intelligence.semantic_spam * 28.0)
            if intelligence.fuzzy_score >= 70:
                factors["маскировка слов"] = min(22.0, (intelligence.fuzzy_score - 60.0) * 0.55)
            if intelligence.fasttext_score and intelligence.fasttext_label in {"spam", "scam", "toxic", "abuse"}:
                factors["текстовая модель"] = min(24.0, intelligence.fasttext_score * 24.0)
            if intelligence.block:
                factors["решение интеллектуального фильтра"] = 20.0
            reasons.extend(intelligence.reasons)

        allow_values = settings.get("domain_whitelist") or settings.get("allowed_domains") or list(policy.allowed_domains or [])
        block_values = settings.get("blocked_domains") or list(policy.blocked_domains or [])
        allowlist = {str(x).casefold().strip(".") for x in allow_values if str(x).strip()}
        blocklist = {str(x).casefold().strip(".") for x in block_values if str(x).strip()}
        url_risk = await url_safety_service.analyze_async(text, allowlist=allowlist, blocklist=blocklist, resolve_redirects=bool(settings.get("resolve_short_links_enabled", False)))
        if url_risk.score:
            factors["безопасность ссылок"] = min(38.0, url_risk.score * 0.48)
            reasons.extend(url_risk.reasons)

        weights = {
            "flood": ("флуд", 20.0), "duplicate": ("повтор сообщений", 14.0), "coordinated": ("координация аккаунтов", 34.0),
            "newcomer_link": ("ссылка новичка", 22.0), "mass_mentions": ("массовые упоминания", 18.0),
            "blocked_word": ("запрещённая фраза", 46.0), "dangerous_file": ("опасный файл", 70.0),
            "invite_link": ("пригласительная ссылка", 22.0), "short_link": ("сокращённая ссылка", 13.0),
            "hidden_link": ("скрытая ссылка", 22.0), "smart_spam": ("умный спам", 26.0), "financial": ("сомнительное финансовое предложение", 25.0),
            "giveaway": ("сомнительный розыгрыш", 21.0), "phishing": ("фишинг", 40.0), "unsafe_media": ("опасный медиаконтент", 58.0),
            "media_duplicate": ("повтор запрещённого изображения", 18.0), "image_text": ("запрещённый текст на изображении", 34.0),
            "suspicious_newcomer": ("подозрительный новичок", 20.0), "caps": ("избыточные заглавные буквы", 7.0),
            "emoji_flood": ("спам эмодзи", 7.0), "line_flood": ("спам строками", 8.0), "raid": ("рейд", 34.0),
        }
        for key, (label, weight) in weights.items():
            raw = signals.get(key)
            if isinstance(raw, bool) and raw:
                factors[label] = weight
            elif isinstance(raw, (int, float)) and raw > 0:
                factors[label] = min(weight, weight * float(raw))

        # Поведенческий антибот-профиль.
        bot_likelihood = _bot_behavior(signals, profile)
        profile.bot_likelihood = max(profile.bot_likelihood * 0.8, bot_likelihood)
        if profile.bot_likelihood >= 0.55:
            factors["автоматизированное поведение"] = min(30.0, profile.bot_likelihood * 30.0)
            reasons.append("поведение похоже на автоматизированную рассылку")

        # Новички проверяются строже только ограниченное время.
        if profile.newcomer_until and profile.newcomer_until > utcnow():
            if any(signals.get(k) for k in ("newcomer_link", "mass_mentions", "unsafe_media", "duplicate")):
                factors["защита новичков"] = 10.0

        # Доверие уменьшает слабые сигналы, но не отменяет опасные файлы/фишинг.
        raw_score = sum(factors.values())
        trust_reduction = max(0.0, min(14.0, (profile.trust_score - 60.0) * 0.28))
        strong = bool(signals.get("dangerous_file") or signals.get("phishing") or signals.get("unsafe_media"))
        if not strong:
            raw_score -= trust_reduction

        level = policy.protection_level if policy.protection_level in PROTECTION_MULTIPLIER else "обычный"
        score = max(0.0, min(100.0, raw_score * PROTECTION_MULTIPLIER[level]))
        thresholds = dict(policy.thresholds or {})
        base_action = _action_from_score(score, thresholds)
        action, ladder_seconds = _ladder_action(profile, policy, base_action)

        mute_seconds = 0
        if action == "mute":
            mute_seconds = ladder_seconds or int(settings.get("risk_mute_seconds", 1800))
        elif action == "quarantine":
            mute_seconds = ladder_seconds or int(settings.get("risk_quarantine_seconds", 3600))

        shadow_only = bool(policy.shadow_mode or settings.get("moderation_shadow_mode", False))
        event = ModerationRiskEvent(
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            risk_score=round(score, 1),
            action=f"shadow:{action}" if shadow_only else action,
            reasons=list(dict.fromkeys(reasons))[:20],
            factors={key: round(value, 2) for key, value in factors.items()},
            text_preview=(text or "")[:500],
        )
        session.add(event)

        if action == "allow":
            profile.clean_messages += 1
            profile.trust_score = min(98.0, profile.trust_score + (0.03 if profile.clean_messages < 200 else 0.01))
            profile.risk_score = max(0.0, profile.risk_score * 0.98)
        else:
            profile.violations += 1
            profile.last_violation_at = utcnow()
            profile.risk_score = min(100.0, max(profile.risk_score, score))
            profile.trust_score = max(0.0, profile.trust_score - max(1.0, score / 18.0))

        context = list(profile.context_memory or [])
        context.append({"текст": (text or "")[:250], "риск": round(score, 1), "действие": action, "время": utcnow().isoformat()})
        profile.context_memory = context[-12:]

        for key, value in factors.items():
            await _metric(session, chat_id, key, value)

        return RiskDecisionV40(
            score=round(score, 1), action=action, reasons=list(dict.fromkeys(reasons))[:12], factors=factors,
            mute_seconds=mute_seconds, shadow_only=shadow_only, trust_score=round(profile.trust_score, 1), protection_level=level,
        )


moderation_engine_v4 = ModerationEngineV40()
