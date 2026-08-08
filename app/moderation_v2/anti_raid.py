from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class RaidSignal:
    severity: float = 0.0
    lockdown: bool = False
    reasons: list[str] = field(default_factory=list)


class AntiRaidService:
    def __init__(self) -> None:
        self.joins: dict[int, deque[float]] = defaultdict(deque)
        self.messages: dict[int, deque[tuple[float, int, str, bool]]] = defaultdict(deque)
        self.locked_until: dict[int, float] = {}

    def observe_join(self, chat_id: int, count: int, settings: dict[str, Any]) -> RaidSignal:
        now = time.monotonic()
        bucket = self.joins[chat_id]
        window = int(settings.get("anti_raid_v2_window_seconds", settings.get("anti_raid_window_seconds", 30)))
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        for _ in range(max(0, count)):
            bucket.append(now)
        threshold = int(settings.get("anti_raid_v2_join_threshold", settings.get("anti_raid_join_threshold", 8)))
        ratio = len(bucket) / max(1, threshold)
        severity = min(100.0, ratio * 70.0)
        reasons = []
        if len(bucket) >= threshold:
            reasons.append(f"массовое вступление: {len(bucket)} за {window} сек")
        if len(bucket) >= threshold * 2:
            severity = 100.0
        lockdown = severity >= float(settings.get("anti_raid_v2_lock_threshold", 75))
        if lockdown:
            self.locked_until[chat_id] = now + int(settings.get("anti_raid_v2_lock_seconds", 300))
        return RaidSignal(severity=severity, lockdown=lockdown, reasons=reasons)

    def observe_message(self, chat_id: int, user_id: int, text: str, *, has_link: bool, settings: dict[str, Any]) -> RaidSignal:
        now = time.monotonic()
        bucket = self.messages[chat_id]
        window = int(settings.get("anti_raid_v2_message_window_seconds", 45))
        while bucket and now - bucket[0][0] > window:
            bucket.popleft()
        normalized = " ".join((text or "").casefold().split())[:400]
        digest = hashlib.sha1(normalized.encode("utf-8", errors="ignore")).hexdigest()[:12] if normalized else ""
        bucket.append((now, user_id, digest, has_link))

        severity = 0.0
        reasons: list[str] = []
        if digest:
            same = [(uid, h) for _, uid, h, _ in bucket if h == digest]
            unique = len({uid for uid, _ in same})
            if unique >= 3:
                severity += min(55.0, 20.0 + unique * 8)
                reasons.append(f"координированный одинаковый текст от {unique} аккаунтов")
        link_users = {uid for _, uid, _, link in bucket if link}
        if len(link_users) >= 4:
            severity += min(45.0, len(link_users) * 7.0)
            reasons.append(f"всплеск ссылок от {len(link_users)} аккаунтов")
        unique_senders = {uid for _, uid, _, _ in bucket}
        if len(bucket) >= 18 and len(unique_senders) >= 7:
            severity += 25.0
            reasons.append("аномальный всплеск активности")
        severity = min(100.0, severity)
        lockdown = severity >= float(settings.get("anti_raid_v2_lock_threshold", 75))
        if lockdown:
            self.locked_until[chat_id] = now + int(settings.get("anti_raid_v2_lock_seconds", 300))
        return RaidSignal(severity=severity, lockdown=lockdown, reasons=reasons)

    def active_lockdown(self, chat_id: int) -> bool:
        until = self.locked_until.get(chat_id, 0.0)
        if until <= time.monotonic():
            self.locked_until.pop(chat_id, None)
            return False
        return True


anti_raid_service = AntiRaidService()
