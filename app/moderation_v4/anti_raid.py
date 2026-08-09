from __future__ import annotations

import hashlib
import statistics
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class AdaptiveRaidSignal:
    severity: float = 0.0
    protection_level: str = "обычный"
    lockdown: bool = False
    reasons: list[str] = field(default_factory=list)


class AdaptiveAntiRaidV40:
    def __init__(self) -> None:
        self._joins: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=500))
        self._messages: dict[int, deque[tuple[float, int, str, bool]]] = defaultdict(lambda: deque(maxlen=1000))
        self._history: dict[int, deque[tuple[int, int]]] = defaultdict(lambda: deque(maxlen=96))
        self._locked_until: dict[int, float] = {}

    def _baseline(self, chat_id: int) -> tuple[float, float]:
        hist = self._history.get(chat_id)
        if not hist:
            return 5.0, 25.0
        joins = [row[0] for row in hist]
        messages = [row[1] for row in hist]
        return max(1.0, statistics.median(joins)), max(5.0, statistics.median(messages))

    def observe_join(self, chat_id: int, count: int, settings: dict[str, Any]) -> AdaptiveRaidSignal:
        now = time.monotonic()
        window = int(settings.get("anti_raid_v4_window_seconds", 60))
        bucket = self._joins[chat_id]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        for _ in range(max(0, count)):
            bucket.append(now)
        base_joins, _ = self._baseline(chat_id)
        fixed = int(settings.get("anti_raid_v4_join_threshold", 10))
        adaptive_threshold = max(fixed, int(base_joins * 3.5))
        ratio = len(bucket) / max(1, adaptive_threshold)
        severity = min(100.0, ratio * 75.0)
        reasons: list[str] = []
        if len(bucket) >= adaptive_threshold:
            reasons.append(f"вступления превышают обычную активность: {len(bucket)} за {window} сек.")
        level = "обычный"
        if severity >= 45:
            level = "усиленный"
        if severity >= 68:
            level = "максимальный"
        if severity >= 82:
            level = "осада"
            self._locked_until[chat_id] = now + int(settings.get("anti_raid_v4_lock_seconds", 300))
        return AdaptiveRaidSignal(severity=severity, protection_level=level, lockdown=level == "осада", reasons=reasons)

    def observe_message(self, chat_id: int, user_id: int, text: str, *, has_link: bool, settings: dict[str, Any]) -> AdaptiveRaidSignal:
        now = time.monotonic()
        window = int(settings.get("anti_raid_v4_message_window_seconds", 60))
        bucket = self._messages[chat_id]
        while bucket and now - bucket[0][0] > window:
            bucket.popleft()
        normalized = " ".join((text or "").casefold().split())[:500]
        digest = hashlib.blake2s(normalized.encode("utf-8", errors="ignore"), digest_size=8).hexdigest() if normalized else ""
        bucket.append((now, user_id, digest, has_link))
        _, base_messages = self._baseline(chat_id)
        severity = 0.0
        reasons: list[str] = []

        unique_senders = {uid for _, uid, _, _ in bucket}
        same_clusters: dict[str, set[int]] = defaultdict(set)
        for _, uid, dig, _ in bucket:
            if dig:
                same_clusters[dig].add(uid)
        coordinated = max((len(v) for v in same_clusters.values()), default=0)
        if coordinated >= 3:
            severity += min(55.0, 20 + coordinated * 7)
            reasons.append(f"одинаковый контент отправляют {coordinated} аккаунта(ов)")
        link_users = {uid for _, uid, _, link in bucket if link}
        if len(link_users) >= 4:
            severity += min(38.0, 8 + len(link_users) * 6)
            reasons.append(f"всплеск ссылок от {len(link_users)} аккаунтов")
        if len(bucket) > max(20, base_messages * 3.0) and len(unique_senders) >= 6:
            severity += 28.0
            reasons.append("скорость сообщений значительно выше обычной")
        severity = min(100.0, severity)
        level = "обычный" if severity < 40 else "усиленный" if severity < 65 else "максимальный" if severity < 82 else "осада"
        if level == "осада":
            self._locked_until[chat_id] = now + int(settings.get("anti_raid_v4_lock_seconds", 300))
        return AdaptiveRaidSignal(severity=severity, protection_level=level, lockdown=level == "осада", reasons=reasons)

    def record_baseline(self, chat_id: int, joins: int, messages: int) -> None:
        self._history[chat_id].append((max(0, joins), max(0, messages)))

    def active_lockdown(self, chat_id: int) -> bool:
        until = self._locked_until.get(chat_id, 0.0)
        if until <= time.monotonic():
            self._locked_until.pop(chat_id, None)
            return False
        return True


adaptive_anti_raid_v4 = AdaptiveAntiRaidV40()
