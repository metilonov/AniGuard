# AniGuard 6.3.1 — Guest Mode Fix

Исправление гостевого вызова AniGuard в Telegram.

## Что изменено

- `guest_message` принудительно добавляется в `allowed_updates` long polling.
- Ответ на гостевой запрос отправляется напрямую через `bot.answer_guest_query(...)`.
- Если Telegram отклоняет HTML/кнопку в guest-result, AniGuard автоматически повторяет ответ в безопасном plain-text формате.
- Ошибки `answerGuestQuery` больше не теряются молча: они пишутся в лог.
- Аналитика Guest Mode сохраняется только после успешного ответа Telegram.
- Для аналитики используются `guest_bot_caller_user` и `guest_bot_caller_chat`, когда Telegram их передаёт.
- Добавлена команда `Гостевой режим` / `Гуест статус` / `guest status` для диагностики.
- В подсказке Guest Mode добавлено ограничение Telegram: гостевые боты не вызываются в секретных чатах и в группах/супергруппах с включённой защитой контента.

## Проверка

- `python -m compileall -q app alembic start.py` — OK.
- Полный pytest: 203 passed, 2 skipped.

## Важно

Guest Mode должен быть включён в BotFather. В диагностике поле `supports_guest_queries` должно показывать `ВКЛ`.
