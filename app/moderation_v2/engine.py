from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.moderation_intelligence import IntelligenceResult

from .models import ModerationRiskEvent
from .offender_memory import offender_memory_service
from .url_safety import url_safety_service


@dataclass(slots=True)
class RiskDecision:
    score: float
    action: str
    reasons: list[str] = field(default_factory=list)
    factors: dict[str, float] = field(default_factory=dict)
    mute_seconds: int = 0

    @property
    def blocks_message(self) -> bool:
        return self.action in {"delete", "mute", "quarantine"}


class ModerationEngineV2:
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
    ) -> RiskDecision:
        memory = await offender_memory_service.get(session, chat_id, user_id)
        factors: dict[str, float] = {}
        reasons: list[str] = []

        if intelligence is not None:
            if intelligence.toxicity:
                factors["toxicity"] = min(30.0, intelligence.toxicity * 30.0)
            if intelligence.semantic_spam:
                factors["semantic_spam"] = min(26.0, intelligence.semantic_spam * 26.0)
            if intelligence.fuzzy_score >= 70:
                factors["fuzzy_obfuscation"] = min(20.0, (intelligence.fuzzy_score - 60.0) * 0.5)
            if intelligence.fasttext_score and intelligence.fasttext_label in {"spam", "scam", "toxic", "abuse"}:
                factors["fasttext"] = min(22.0, intelligence.fasttext_score * 22.0)
            if intelligence.block:
                factors["intelligence_block"] = max(factors.get("intelligence_block", 0.0), 18.0)
            reasons.extend(intelligence.reasons)

        allow_values = settings.get("domain_whitelist") or settings.get("allowed_domains") or []
        block_values = settings.get("blocked_domains") or []
        allowlist = {str(x).casefold().strip(".") for x in allow_values if str(x).strip()}
        blocklist = {str(x).casefold().strip(".") for x in block_values if str(x).strip()}
        url_risk = await url_safety_service.analyze_async(
            text,
            allowlist=allowlist,
            blocklist=blocklist,
            resolve_redirects=bool(settings.get("resolve_short_links_enabled", False)),
        )
        if url_risk.score:
            factors["url_safety"] = min(35.0, url_risk.score * 0.45)
            reasons.extend(url_risk.reasons)

        weighted = {
            "flood": 18.0,
            "duplicate": 12.0,
            "coordinated": 32.0,
            "newcomer": 8.0,
            "newcomer_link": 20.0,
            "mass_mentions": 18.0,
            "blocked_word": 45.0,
            "dangerous_file": 65.0,
            "invite_link": 24.0,
            "short_link": 12.0,
            "hidden_link": 20.0,
            "smart_spam": 24.0,
            "financial": 24.0,
            "giveaway": 20.0,
            "phishing": 36.0,
            "unsafe_media": 55.0,
            "media_duplicate": 14.0,
            "image_text": 30.0,
            "suspicious_newcomer": 18.0,
            "caps": 8.0,
            "emoji_flood": 7.0,
            "line_flood": 8.0,
            "raid": 30.0,
        }
        for name, weight in weighted.items():
            raw = signals.get(name)
            if isinstance(raw, bool) and raw:
                factors[name] = weight
            elif isinstance(raw, (int, float)) and raw > 0:
                factors[name] = min(weight, weight * float(raw))

        history_risk = offender_memory_service.history_risk(memory)
        if history_risk:
            factors["history"] = history_risk
            if history_risk >= 10:
                reasons.append("учтена история повторных нарушений")

        # Saturating combination: several independent signals matter more than a single weak detector.
        raw_score = sum(factors.values())
        score = min(100.0, raw_score)
        warn_t = float(settings.get("risk_warn_threshold", 35))
        delete_t = float(settings.get("risk_delete_threshold", 55))
        mute_t = float(settings.get("risk_mute_threshold", 75))
        quarantine_t = float(settings.get("risk_quarantine_threshold", 90))

        if score >= quarantine_t:
            action = "quarantine"
            mute_seconds = int(settings.get("risk_quarantine_seconds", 3600))
        elif score >= mute_t:
            action = "mute"
            mute_seconds = int(settings.get("risk_mute_seconds", 1800))
        elif score >= delete_t:
            action = "delete"
            mute_seconds = 0
        elif score >= warn_t:
            action = "warn"
            mute_seconds = 0
        else:
            action = "allow"
            mute_seconds = 0

        event = ModerationRiskEvent(
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            risk_score=score,
            action=action,
            reasons=list(dict.fromkeys(reasons))[:20],
            factors={key: round(value, 2) for key, value in factors.items()},
            text_preview=(text or "")[:500],
        )
        session.add(event)

        if action == "allow":
            await offender_memory_service.record_clean(session, chat_id, user_id)
        elif action == "warn":
            await offender_memory_service.record_violation(session, chat_id, user_id, score, tag="warn")
        else:
            await offender_memory_service.record_violation(
                session,
                chat_id,
                user_id,
                score,
                severe=action in {"mute", "quarantine"},
                tag=action,
            )

        return RiskDecision(
            score=round(score, 1),
            action=action,
            reasons=list(dict.fromkeys(reasons))[:12],
            factors=factors,
            mute_seconds=mute_seconds,
        )


moderation_engine_v2 = ModerationEngineV2()
