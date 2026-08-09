# AniGuard V5.5 — Moderation Intelligence 2.0 + Living MMO

V5.5 объединяет автомодерацию, OSS-интеграции V5.4 и мир шиноби в общие runtime-системы.

## Автомодерация

- **Moderation Engine 2.0**: единый risk-score 0–100 из токсичности, semantic spam, RapidFuzz/Aho-Corasick, URL-risk, flood, coordinated spam, newcomer risk, media и истории нарушителя.
- Решения: `allow → warn → delete → mute → quarantine`, пороги настраиваются.
- **Offender Memory**: trust score, risk points, severe violations, decay по времени и восстановление доверия.
- **AntiRaid 2.0**: массовые входы, одинаковые сообщения от разных аккаунтов, всплески ссылок и автоматический lockdown с таймером открытия.
- **Media Memory**: pHash хранится в БД; похожие изображения находятся после перезапуска и после перекодирования Telegram; unsafe-флаг наследуется близкими hash.
- **Anti-Scam URL**: allowlist + blocklist, IP URLs, credentials, IDN/punycode, suspicious TLD, shorteners, mixed alphabets, brand spoofing. Опционально умеет безопасно раскрывать redirect chain известных shorteners.
- **Moderation Sandbox**: проверяет текст без удаления сообщений и наказаний.
- **False-positive feedback**: администратор может отметить risk-event ошибочным; reputation/risk пользователя автоматически корректируются.

## Runtime / эксплуатация

- Тяжёлые OCR/ML задачи проходят через bounded async worker queue.
- Redis имеет in-memory fallback и используется как backend для cache, rate limits, locks и matchmaking/raid queues.
- APScheduler запускает World Director каждые 15 минут и очистку media cache.
- Alembic V5.5 автоматически создаёт новые таблицы; `Base.metadata.create_all()` остаётся fallback для старых установок.
- Sentry остаётся полностью опциональным и не отправляет PII по умолчанию.
- `/api/v55/health` + owner-only расширенный health endpoint.
- Plugin Registry показывает статус модулей V5.5.

## мир шиноби Director 2.0

- Живые world ticks, global tension и временные события.
- Storm/border tension/active wars реально перекрывают маршруты NetworkX.
- Территории имеют владельца, resource и danger; захват меняет мировой state.
- Процедурные миссии используют текущие events и территории.
- Economy 2.0 учитывает stock/demand, shortages, trade boom, контролируемые ресурсные территории, перекрытые маршруты и налог деревни 0–5%.
- Price history хранится в world state.
- Village Wars: mobilization, front score, supply/logistics, reconnaissance/intel, automatic resolution, энергия и награды за вклад.
- PvP 2.0: отдельные рейтинги `1v1`, `3v3`, `clan`, matchmaking по rating + combat power, Redis queue.
- Global raid queue использует тот же Redis/in-memory runtime.
- NPC Memory 2.0: Sentence Transformers при включённом heavy-mode, lexical fallback без тяжёлой модели.
- Lineage: ancestors, inherited narrative traits, rare latent genetics; без прямого P2W boost.

## Новые команды

- `/v55`, `/health55` — runtime/plugins (owner).
- `/modsandbox <текст>` — sandbox автомодерации (owner).
- `/director` — состояние живого мира.
- `/route55 konoha kiri` — живой маршрут.
- `/mission55` — процедурная миссия.
- `/match55 1v1|3v3|clan` — подбор соперников.
- `/match55 queue 3v3` — очередь PvP.
- `/raidqueue55 join|leave` — очередь глобального рейда.
- `/economy55 kunai` — цена с факторами мира.
- `/economy55 history kunai` — история цены.
- `/tax55 3` — налог деревни (только Kage, 0–5%).
- `/lineage55` — родословная.
- `/npcmemory55 kakashi <запрос>` — семантическая память NPC.
- `/war55 start kiri` — мобилизация (Kage).
- `/war55 fight ID`, `/war55 supply ID`, `/war55 recon ID` — фронт/снабжение/разведка.
- `/capture55 forest-border` — захват территории.

## Новые таблицы

- `offender_memories`
- `moderation_risk_events`
- `raid_incidents`
- `media_fingerprints`
- `naruto_world_director`
- `naruto_village_wars_v55`
- `naruto_npc_semantic_memories`
- `naruto_lineages_v55`
- `naruto_pvp_ratings_v55`

## Основные env-параметры

```env
MODERATION_V2_ENABLED=true
MODERATION_WORKER_COUNT=1
MODERATION_WORKER_QUEUE_SIZE=32
MODERATION_WORKER_TIMEOUT_SECONDS=25
RISK_WARN_THRESHOLD=35
RISK_DELETE_THRESHOLD=55
RISK_MUTE_THRESHOLD=75
RISK_QUARANTINE_THRESHOLD=90
RISK_MUTE_SECONDS=1800
RISK_QUARANTINE_SECONDS=3600
ANTI_RAID_V2_ENABLED=true
ANTI_RAID_V2_LOCK_THRESHOLD=75
ANTI_RAID_V2_LOCK_SECONDS=300
ALEMBIC_AUTO_MIGRATE=true
REDIS_URL=
SENTRY_DSN=
INTELLIGENCE_HEAVY_ENABLED=false
```

Heavy-mode оставлен выключенным по умолчанию: Detoxify и Sentence Transformers могут потребовать заметно больше RAM.
