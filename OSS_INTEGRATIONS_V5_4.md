# AniGuard V5.4 — OSS Intelligence + MMO Stack

В сборку интегрированы выбранные open-source проекты:

1. Detoxify — тяжёлая multilingual токсичность, lazy-load.
2. RapidOCR — OCR текста с фото.
5. Sentence Transformers — семантический спам, lazy-load.
7. RapidFuzz — поиск замаскированных запрещённых фраз.
8. pyahocorasick — быстрый поиск по большим словарям.
9. tldextract — нормализация и анализ доменов.
10. ImageHash — perceptual hash похожих изображений.
11. fastText — локальный пользовательский классификатор, если задан FASTTEXT_MODEL_PATH.
12. Lingua — определение языка.
13. Redis — распределённый runtime cache/backend; опционально через REDIS_URL.
14. APScheduler — фоновые задания, очистка медиа-кэша.
15. transitions — конечный автомат живых миссий.
16. NetworkX — граф маршрутов деревень, команда /route.
17. OpenSkill — рейтинг PvP арены.
18. Alembic — окружение миграций БД.
19. Tenacity — retry transient runtime/Redis операций.
20. Sentry SDK — сбор ошибок при наличии SENTRY_DSN.

## Команды

- `/integrations` или `/oss` — статус 17 интеграций (только ADMIN_IDS).
- `/route kiri` / `/маршрут ки́ри` — маршрут от деревни игрока через NetworkX.

## Режим ресурсов

Лёгкие алгоритмы работают при `INTELLIGENCE_ENABLED=true`.
Detoxify и Sentence Transformers не загружают модели в RAM, пока не включено:

`INTELLIGENCE_HEAVY_ENABLED=true`

Это специально сделано для хоста с ограниченной памятью.

## БД

Alembic добавлен без удаления старых runtime-миграций `app/db.py`.

Создать миграцию:

`alembic revision --autogenerate -m "change"`

Применить:

`alembic upgrade head`
