# Политика безопасности AniGuard

## Секреты

Не коммитьте `.env`, Telegram bot token, GitHub PAT, SSH private keys, PostgreSQL/Redis passwords или Sentry credentials. В репозитории хранится только `.env.example`.

## Production

- `DEV_MODE=false`
- `WEBAPP_URL=https://...`
- `ADMIN_URL=https://...`
- настройте `REDIS_URL`, если возможно более одного процесса;
- применяйте Alembic migrations перед запуском новой версии;
- не публикуйте приватные media URL из панели — они временные, но являются bearer-ссылками.

## Проверка перед релизом

```bash
python -m compileall -q app alembic
pytest -q
```

После push GitHub Actions дополнительно запускает `pip-audit` и `bandit`.

## Если секрет утёк

Не пытайтесь просто удалить его из последнего коммита. Сначала немедленно отзовите/перевыпустите секрет у провайдера, затем очистите историю Git при необходимости и задеплойте новые значения.

## Сообщения об уязвимостях

Не публикуйте рабочий exploit и реальные production credentials в открытых issue. Передавайте минимальный воспроизводимый пример без чужих данных.
