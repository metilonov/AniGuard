from __future__ import annotations

import importlib.util
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class PluginDescriptor:
    key: str
    title: str
    category: str
    module: str
    description: str
    enabled: bool = True

    def status(self) -> dict[str, object]:
        try:
            if self.module.startswith("app."):
                app_root = Path(__file__).resolve().parents[1]
                parts = self.module.split(".")[1:]
                module_file = app_root.joinpath(*parts).with_suffix(".py")
                package_dir = app_root.joinpath(*parts)
                installed = module_file.is_file() or (package_dir / "__init__.py").is_file()
            else:
                installed = importlib.util.find_spec(self.module) is not None
        except Exception:
            installed = False
        payload = asdict(self)
        payload["installed"] = installed
        payload["healthy"] = bool(self.enabled and installed)
        return payload


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, PluginDescriptor] = {}

    def register(self, plugin: PluginDescriptor) -> None:
        self._plugins[plugin.key] = plugin

    def all(self) -> list[dict[str, object]]:
        return [plugin.status() for plugin in self._plugins.values()]

    def health(self) -> dict[str, object]:
        items = self.all()
        return {
            "total": len(items),
            "healthy": sum(1 for item in items if item["healthy"]),
            "plugins": items,
        }


plugin_registry = PluginRegistry()

for item in [
    PluginDescriptor("moderation-v2", "Moderation Engine 2.0", "moderation", "app.moderation_v2.engine", "Единый risk-score и решения."),
    PluginDescriptor("offender-memory", "Память нарушителя", "moderation", "app.moderation_v2.offender_memory", "Decay, доверие и история нарушений."),
    PluginDescriptor("anti-raid-v2", "AntiRaid 2.0", "moderation", "app.moderation_v2.anti_raid", "Массовые входы, ссылки и координированный спам."),
    PluginDescriptor("media-memory", "Media Memory", "moderation", "app.moderation_v2.media_memory", "pHash-память запрещённых и повторных изображений."),
    PluginDescriptor("url-safety", "Anti-Scam URL", "moderation", "app.moderation_v2.url_safety", "IDN/punycode, shorteners, brand spoofing."),
    PluginDescriptor("worker-pool", "Moderation Worker Pool", "runtime", "app.moderation_v2.worker", "Очередь тяжёлых OCR/ML задач."),
    PluginDescriptor("world-director", "MMO Director 2.0", "game", "app.naruto_game.v55.director", "Фоновые события и тики мира."),
    PluginDescriptor("live-world", "Live World Graph", "game", "app.naruto_game.v55.world", "Маршруты, блокада, территории."),
    PluginDescriptor("pvp-v2", "PvP 2.0", "game", "app.naruto_game.v55.pvp", "Matchmaking по рейтингу и силе."),
    PluginDescriptor("village-wars", "Village Wars", "game", "app.naruto_game.v55.wars", "Фронты, логистика и счёт войны."),
    PluginDescriptor("npc-memory-v2", "NPC Memory 2.0", "game", "app.naruto_game.v55.npc_memory", "Семантическое извлечение важных воспоминаний."),
    PluginDescriptor("procedural-missions", "Procedural Missions 2.0", "game", "app.naruto_game.v55.missions", "Сборка миссий из модулей и состояния мира."),
    PluginDescriptor("economy-v2", "Economy 2.0", "game", "app.naruto_game.v55.economy", "Динамические цены и дефицит."),
    PluginDescriptor("lineage", "Lineage & Genetics", "game", "app.naruto_game.v55.lineage", "Родословные и наследуемые сюжетные черты."),
    PluginDescriptor("redis-runtime", "Redis Runtime", "runtime", "app.integrations.runtime", "Кэш, rate limits и распределённые локи."),
    PluginDescriptor("alembic", "Alembic Migrations", "runtime", "app.migrations", "Безопасные миграции схемы без потери прогресса."),
    PluginDescriptor("sentry", "Sentry Monitor", "runtime", "app.integrations.runtime", "Сбор исключений и диагностика производства."),
    PluginDescriptor("admin-analytics", "Admin Analytics", "moderation", "app.moderation_v2.analytics", "Risk-события, false-positive и статистика автомодерации."),
    PluginDescriptor("health", "Health Monitor", "runtime", "app.v55_api", "Состояние DB/Redis/очередей/плагинов."),
]:
    plugin_registry.register(item)
