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

for legacy_item in [
    PluginDescriptor("moderation-v2", "Модерация 2.0 (совместимость)", "совместимость", "app.moderation_v2.engine", "Старый движок модерации остаётся доступен для миграции правил."),
    PluginDescriptor("offender-memory", "Память нарушителей (совместимость)", "совместимость", "app.moderation_v2.offender_memory", "Совместимость истории нарушений V5.5."),
    PluginDescriptor("anti-raid-v2", "Защита от рейдов 2.0 (совместимость)", "совместимость", "app.moderation_v2.anti_raid", "Совместимость старой защиты от рейдов."),
    PluginDescriptor("world-director", "Режиссёр мира 2.0 (совместимость)", "совместимость", "app.naruto_game.v55.director", "Совместимость мировых событий V5.5."),
    PluginDescriptor("live-world", "Живой мир 2.0 (совместимость)", "совместимость", "app.naruto_game.v55.world", "Совместимость карты и мира V5.5."),
    PluginDescriptor("pvp-v2", "PvP 2.0 (совместимость)", "совместимость", "app.naruto_game.v55.pvp", "Совместимость рейтингов V5.5."),
    PluginDescriptor("village-wars", "Войны деревень (совместимость)", "совместимость", "app.naruto_game.v55.wars", "Совместимость войн деревень V5.5."),
    PluginDescriptor("npc-memory-v2", "Память NPC 2.0 (совместимость)", "совместимость", "app.naruto_game.v55.npc_memory", "Совместимость памяти NPC V5.5."),
    PluginDescriptor("procedural-missions", "Процедурные миссии (совместимость)", "совместимость", "app.naruto_game.v55.missions", "Совместимость генератора миссий V5.5."),
    PluginDescriptor("economy-v2", "Экономика 2.0 (совместимость)", "совместимость", "app.naruto_game.v55.economy", "Совместимость экономики V5.5."),
    PluginDescriptor("lineage", "Родословная (совместимость)", "совместимость", "app.naruto_game.v55.lineage", "Совместимость родословной V5.5."),
    PluginDescriptor("admin-analytics", "Аналитика администратора (совместимость)", "совместимость", "app.moderation_v2.analytics", "Совместимость аналитики V5.5."),
]:
    plugin_registry.register(legacy_item)

for item in [
    PluginDescriptor("moderation-v4", "Модерация 4.0", "модерация", "app.moderation_v4.engine", "Контекстный уровень риска, доверие, наказания и теневой режим."),
    PluginDescriptor("appeals-v4", "Апелляции", "модерация", "app.moderation_v4.appeals", "Пересмотр автоматических наказаний и учёт ложных срабатываний."),
    PluginDescriptor("anti-raid-v4", "Адаптивная защита от рейдов", "модерация", "app.moderation_v4.anti_raid", "Аномальные входы, координированный спам и режим осады."),
    PluginDescriptor("moderation-analytics-v4", "Аналитика модерации", "модерация", "app.moderation_v4.analytics", "Точность фильтров, уровень риска и журнал решений."),
    PluginDescriptor("media-memory", "Память изображений", "модерация", "app.moderation_v2.media_memory", "Визуальные отпечатки запрещённых и повторных изображений."),
    PluginDescriptor("url-safety", "Защита от мошеннических ссылок", "модерация", "app.moderation_v2.url_safety", "Подмены доменов, сокращатели и подозрительные ссылки."),
    PluginDescriptor("worker-pool", "Обработчики тяжёлых проверок", "система", "app.moderation_v2.worker", "Очередь распознавания текста и нейросетевых проверок."),
    PluginDescriptor("world-v60", "Живой мир шиноби", "игра", "app.naruto_game.v6.world", "Погода, маршруты, территории, экспедиции и события мира."),
    PluginDescriptor("director-v60", "Режиссёр мира шиноби", "игра", "app.naruto_game.v6.director", "Цепочки мировых событий и скрытые угрозы."),
    PluginDescriptor("battle-v60", "Боевая система 6.0", "игра", "app.naruto_game.v6.battle", "Стили боя, печати, стихии, скрытность, ранения и запретные техники."),
    PluginDescriptor("progression-v60", "Путь шиноби 6.0", "игра", "app.naruto_game.v6.progression", "Собственные техники, судьба, призывы, режим мудреца и родословная."),
    PluginDescriptor("social-v60", "Связи шиноби 6.0", "игра", "app.naruto_game.v6.social", "Команды, отношения, соперники, маскировка и плен."),
    PluginDescriptor("economy-v60", "Экономика мира шиноби", "игра", "app.naruto_game.v6.economy", "Региональные цены, караваны, торговля, крафт и уникальные реликвии."),
    PluginDescriptor("cards-v56", "Карточки персонажей", "игра", "app.naruto_game.card_media", "Русские карточки персонажей с редкостью и характеристиками."),
    PluginDescriptor("redis-runtime", "Быстрые игровые состояния", "система", "app.integrations.runtime", "Кэш, ограничения частоты, блокировки и очереди."),
    PluginDescriptor("alembic", "Миграции базы", "система", "app.migrations", "Обновление структуры базы без удаления прогресса."),
    PluginDescriptor("sentry", "Диагностика ошибок", "система", "app.integrations.runtime", "Сбор исключений и диагностика работы бота."),
    PluginDescriptor("health", "Состояние сервера", "система", "app.v60_api", "Состояние мира, модерации и основных подсистем."),
]:
    plugin_registry.register(item)
