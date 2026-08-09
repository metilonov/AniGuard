from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException, status

from app.config import get_settings


@dataclass(slots=True)
class TelegramUser:
    id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    language_code: str | None = None
    auth_date: int = 0
    is_dev: bool = False


def validate_init_data(init_data: str, bot_token: str, max_age: int = 3600) -> TelegramUser:
    if not init_data:
        raise ValueError("Пустые данные авторизации Telegram")

    if len(init_data.encode("utf-8", errors="ignore")) > 16_384:
        raise ValueError("Слишком большой пакет авторизации Telegram")
    pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=False)
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("Повторяющиеся поля авторизации Telegram")
    values = dict(pairs)
    received_hash = values.pop("hash", None)
    if not received_hash:
        raise ValueError("Отсутствует подпись Telegram")

    data_check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated_hash, received_hash):
        raise ValueError("Неверная подпись Telegram")

    try:
        auth_date = int(values.get("auth_date", "0"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Некорректное время авторизации Telegram") from exc
    now = int(time.time())
    if auth_date <= 0 or now - auth_date > max_age or auth_date > now + 30:
        raise ValueError("Авторизация Telegram устарела")

    user_raw = values.get("user")
    if not user_raw:
        raise ValueError("В авторизации Telegram отсутствует пользователь")
    user = json.loads(user_raw)
    if not isinstance(user, dict):
        raise ValueError("Некорректные данные пользователя Telegram")
    user_id = int(user["id"])
    if user_id <= 0:
        raise ValueError("Некорректный Telegram ID")
    return TelegramUser(
        id=user_id,
        first_name=str(user.get("first_name") or "Пользователь")[:128],
        last_name=user.get("last_name"),
        username=user.get("username"),
        language_code=user.get("language_code"),
        auth_date=auth_date,
        is_dev=False,
    )


def _secure_equal(left: str, right: str) -> bool:
    return bool(left and right) and hmac.compare_digest(left.encode(), right.encode())


async def current_telegram_user(
    x_telegram_init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
    x_dev_user_id: int | None = Header(default=None, alias="X-Dev-User-Id"),
    x_dev_access_token: str | None = Header(default=None, alias="X-Dev-Access-Token"),
) -> TelegramUser:
    settings = get_settings()
    if settings.dev_mode and x_dev_user_id:
        # Раньше одного X-Dev-User-Id было достаточно, что позволяло подменить
        # пользователя при ошибочно включённом DEV_MODE на публичном сервере.
        expected = settings.dev_access_token.strip()
        if len(expected) < 24 or not _secure_equal(x_dev_access_token or "", expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Режим разработчика требует отдельный секрет доступа",
            )
        return TelegramUser(
            id=int(x_dev_user_id),
            first_name="Разработчик",
            username="dev",
            auth_date=int(time.time()),
            is_dev=True,
        )
    try:
        return validate_init_data(
            x_telegram_init_data or "",
            settings.bot_token,
            settings.init_data_max_age,
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Не удалось подтвердить авторизацию Telegram",
        ) from exc


def ensure_owner_identity(user: TelegramUser) -> None:
    """Защита особо чувствительных действий панели владельца."""
    settings = get_settings()
    if user.id not in settings.admin_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Раздел доступен только владельцу AniGuard",
        )
    if user.is_dev:
        return
    now = int(time.time())
    if user.auth_date <= 0 or now - user.auth_date > settings.admin_auth_max_age:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Для этого действия нужно заново открыть панель через Telegram",
        )


def _payment_signing_key(bot_token: str) -> bytes:
    return hashlib.sha256(("AniGuard:payment:v1:" + bot_token).encode()).digest()


def create_premium_payment_payload(chat_id: int, user_id: int, plan_code: str) -> str:
    """Создаёт короткий HMAC-подписанный payload для Telegram Stars."""
    settings = get_settings()
    issued = int(time.time())
    nonce = secrets.token_hex(5)
    body = f"agp:{int(chat_id)}:{int(user_id)}:{plan_code}:{issued}:{nonce}"
    signature = hmac.new(
        _payment_signing_key(settings.bot_token), body.encode(), hashlib.sha256
    ).hexdigest()[:24]
    payload = f"{body}:{signature}"
    if len(payload.encode("utf-8")) > 128:
        raise ValueError("Слишком длинные параметры счёта")
    return payload


def parse_premium_payment_payload(payload: str) -> tuple[int, int, str]:
    settings = get_settings()
    parts = payload.split(":")
    if len(parts) != 7 or parts[0] != "agp":
        raise ValueError("Некорректный формат счёта")
    body = ":".join(parts[:-1])
    expected = hmac.new(
        _payment_signing_key(settings.bot_token), body.encode(), hashlib.sha256
    ).hexdigest()[:24]
    if not hmac.compare_digest(expected, parts[-1]):
        raise ValueError("Подпись счёта не прошла проверку")
    try:
        chat_id = int(parts[1])
        user_id = int(parts[2])
        issued = int(parts[4])
    except (TypeError, ValueError) as exc:
        raise ValueError("Некорректные параметры счёта") from exc
    now = int(time.time())
    if issued <= 0 or issued > now + 30 or now - issued > settings.payment_payload_max_age:
        raise ValueError("Срок действия счёта истёк")
    if user_id <= 0:
        raise ValueError("Некорректный владелец счёта")
    return chat_id, user_id, parts[3]



def _media_signing_key(bot_token: str) -> bytes:
    return hashlib.sha256(("AniGuard:media:v1:" + bot_token).encode()).digest()


def create_media_access_token(kind: str, entity_id: int, *, ttl_seconds: int = 3600) -> str:
    """Короткая подпись для приватного изображения, которое <img> грузит без auth-header."""
    settings = get_settings()
    safe_kind = "".join(ch for ch in kind if ch.isalnum() or ch in {"-", "_"})[:32]
    if not safe_kind or safe_kind != kind:
        raise ValueError("Некорректный тип медиа")
    expires = int(time.time()) + max(60, min(int(ttl_seconds), 86_400))
    body = f"{safe_kind}:{int(entity_id)}:{expires}"
    signature = hmac.new(
        _media_signing_key(settings.bot_token), body.encode(), hashlib.sha256
    ).hexdigest()[:32]
    return f"{expires}.{signature}"


def verify_media_access_token(kind: str, entity_id: int, token: str) -> None:
    settings = get_settings()
    try:
        expires_raw, signature = (token or "").split(".", 1)
        expires = int(expires_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Недействительная ссылка на медиа") from exc
    now = int(time.time())
    if expires < now or expires > now + 86_430:
        raise ValueError("Срок ссылки на медиа истёк")
    body = f"{kind}:{int(entity_id)}:{expires}"
    expected = hmac.new(
        _media_signing_key(settings.bot_token), body.encode(), hashlib.sha256
    ).hexdigest()[:32]
    if not hmac.compare_digest(expected, signature):
        raise ValueError("Недействительная ссылка на медиа")

def scoped_idempotency_key(user_id: int, raw_key: str | None) -> str:
    """Не даёт ключу идемпотентности одного пользователя пересечься с другим."""
    settings = get_settings()
    value = (raw_key or secrets.token_urlsafe(24)).strip()
    if not value or len(value) > 256:
        raise ValueError("Некорректный ключ идемпотентности")
    digest = hmac.new(
        _payment_signing_key(settings.bot_token),
        f"case:{int(user_id)}:{value}".encode(),
        hashlib.sha256,
    ).hexdigest()[:56]
    return f"c:{digest}"


async def enforce_rate_limit(user_id: int, action: str, *, limit: int, window_seconds: int) -> None:
    from app.integrations.runtime import integration_runtime
    allowed, _ = await integration_runtime.rate_limit(
        f"security:{action}:{int(user_id)}", limit=limit, window_seconds=window_seconds
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много запросов. Повторите попытку позже.",
        )
