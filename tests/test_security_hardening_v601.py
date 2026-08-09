
import asyncio
import secrets
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image

import app.security as security
from app.upload_security import sanitize_image_bytes


def fake_settings(**overrides):
    base = dict(
        bot_token="123456:SECURITY_TEST_TOKEN",
        dev_mode=False,
        dev_access_token="",
        init_data_max_age=3600,
        admin_auth_max_age=900,
        payment_payload_max_age=172800,
        admin_ids={42},
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_signed_payment_rejects_tampering(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: fake_settings())
    payload = security.create_premium_payment_payload(-100123, 42, "group_1m")
    assert security.parse_premium_payment_payload(payload) == (-100123, 42, "group_1m")

    parts = payload.split(":")
    parts[2] = "43"
    with pytest.raises(ValueError):
        security.parse_premium_payment_payload(":".join(parts))

    parts = payload.split(":")
    parts[3] = "group_12m"
    with pytest.raises(ValueError):
        security.parse_premium_payment_payload(":".join(parts))


def test_signed_payment_fuzz_mutations_are_rejected(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: fake_settings())
    payload = security.create_premium_payment_payload(-100123, 42, "group_1m")
    alphabet = "0123456789abcdefXYZ"
    for _ in range(300):
        i = secrets.randbelow(len(payload))
        changed = secrets.choice(alphabet)
        if changed == payload[i]:
            changed = "Q"
        mutant = payload[:i] + changed + payload[i + 1:]
        with pytest.raises((ValueError, TypeError)):
            security.parse_premium_payment_payload(mutant)


def test_idempotency_key_is_scoped_per_user(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: fake_settings())
    a = security.scoped_idempotency_key(1, "same-browser-request")
    b = security.scoped_idempotency_key(2, "same-browser-request")
    assert a != b
    assert a == security.scoped_idempotency_key(1, "same-browser-request")
    assert len(a) <= 64


def test_dev_user_id_alone_cannot_impersonate(monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: fake_settings(dev_mode=True, dev_access_token="A" * 32),
    )
    async def attack():
        with pytest.raises(HTTPException) as caught:
            await security.current_telegram_user(
                x_telegram_init_data=None,
                x_dev_user_id=42,
                x_dev_access_token=None,
            )
        assert caught.value.status_code == 401
    asyncio.run(attack())


def test_dev_bypass_requires_secret(monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: fake_settings(dev_mode=True, dev_access_token="B" * 32),
    )
    async def run():
        user = await security.current_telegram_user(
            x_telegram_init_data=None,
            x_dev_user_id=42,
            x_dev_access_token="B" * 32,
        )
        assert user.id == 42 and user.is_dev is True
    asyncio.run(run())


def test_uploaded_image_is_reencoded_and_polyglot_tail_removed():
    source = BytesIO()
    Image.new("RGB", (40, 40), (120, 30, 20)).save(source, "PNG")
    malicious = source.getvalue() + b"<script>alert('xss')</script>"
    safe, suffix = sanitize_image_bytes(malicious, max_bytes=1024 * 1024)
    assert suffix == ".webp"
    assert b"<script>" not in safe
    with Image.open(BytesIO(safe)) as image:
        assert image.format == "WEBP"
        assert image.size == (40, 40)


def test_fake_image_is_rejected():
    with pytest.raises(ValueError):
        sanitize_image_bytes(b"<html><script>alert(1)</script></html>", max_bytes=1024)


def test_v60_moderation_endpoint_is_not_public_anymore():
    source = (Path(__file__).resolve().parents[1] / "app" / "v60_api.py").read_text("utf-8")
    block = source[source.index('@router.get("/moderation/{chat_id}")'):]
    assert "Depends(current_telegram_user)" in block
    assert "require_chat_admin" in block


def test_admin_stored_xss_sinks_are_escaped():
    html = (Path(__file__).resolve().parents[1] / "app" / "static" / "admin.html").read_text("utf-8")
    required = [
        "${escapeHtml(user.name)}",
        "${escapeHtml(chat.name)}",
        "${escapeHtml(ticket.title)}",
        "${escapeHtml(ticket.text)}",
        "${escapeHtml(item.text || '')}",
    ]
    for marker in required:
        assert marker in html


def test_public_health_does_not_reveal_infrastructure():
    source = (Path(__file__).resolve().parents[1] / "app" / "v55_api.py").read_text("utf-8")
    section = source[source.index('async def public_health'):source.index('@router.get("/admin/v55/health")')]
    assert '"database"' not in section
    assert '"moderation_workers"' not in section
    assert '"runtime"' not in section


def test_init_data_rejects_duplicate_fields(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: fake_settings())
    with pytest.raises(ValueError):
        security.validate_init_data(
            "auth_date=1&auth_date=2&user=%7B%22id%22%3A1%7D&hash=00",
            "123456:SECURITY_TEST_TOKEN",
        )


def test_media_token_rejects_id_tampering(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: fake_settings())
    token = security.create_media_access_token("user-avatar", 111, ttl_seconds=600)
    security.verify_media_access_token("user-avatar", 111, token)
    with pytest.raises(ValueError):
        security.verify_media_access_token("user-avatar", 112, token)
    with pytest.raises(ValueError):
        security.verify_media_access_token("chat-avatar", 111, token)


def test_media_endpoints_require_signed_tokens():
    source = (Path(__file__).resolve().parents[1] / "app" / "api.py").read_text("utf-8")
    for marker in (
        'verify_media_access_token("admin-avatar", 0, token)',
        'verify_media_access_token("user-avatar", user_id, token)',
        'verify_media_access_token("chat-avatar", chat_id, token)',
        'verify_media_access_token("welcome", chat_id, token)',
    ):
        assert marker in source


def test_ffmpeg_network_protocols_are_disabled():
    source = (Path(__file__).resolve().parents[1] / "app" / "media_safety.py").read_text("utf-8")
    assert source.count('"file,pipe"') >= 2
    assert "LOCAL_MEDIA_MAX_PIXELS" in source
    assert "LOCAL_MEDIA_MAX_DIMENSION" in source


def test_shortlink_ssrf_blocks_local_and_nonstandard_ports():
    from app.moderation_v2.url_safety import URLSafetyService
    service = URLSafetyService()

    async def run():
        assert await service._host_is_public("127.0.0.1") is False
        assert await service._host_is_public("::1") is False
        assert await service._host_is_public("localhost") is False
        assert await service._resolve_redirect_chain("http://bit.ly:8080/test") == []
        assert await service._resolve_redirect_chain("file:///etc/passwd") == []
    asyncio.run(run())


def test_backup_restore_verifies_checksum_before_privileged_restore():
    source = (Path(__file__).resolve().parents[1] / "app" / "feature_services.py").read_text("utf-8")
    section = source[source.index("async def restore_backup_snapshot"):]
    assert "compare_digest" in section
    assert "Резервная копия повреждена или была изменена" in section


def test_premium_precheckout_uses_one_time_server_intent():
    bot_source = (Path(__file__).resolve().parents[1] / "app" / "bot.py").read_text("utf-8")
    payment_source = (Path(__file__).resolve().parents[1] / "app" / "payment_security.py").read_text("utf-8")
    assert "reserve_premium_invoice" in bot_source
    assert "consume_premium_invoice" in bot_source
    assert 'row.status = "prechecked"' in payment_source
    assert 'row.status = "paid"' in payment_source
    assert "with_for_update()" in payment_source


def test_premium_intent_state_machine_rejects_replay():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import PremiumInvoiceIntent
    from app.payment_security import (
        register_premium_invoice_intent,
        reserve_premium_invoice,
        consume_premium_invoice,
    )

    class AsyncSessionAdapter:
        def __init__(self, sync_session):
            self.sync = sync_session
        async def scalar(self, statement):
            return self.sync.scalar(statement)
        def add(self, row):
            self.sync.add(row)
        async def flush(self):
            self.sync.flush()

    engine = create_engine("sqlite:///:memory:")
    PremiumInvoiceIntent.__table__.create(engine)
    payload = "agp:test-intent"

    async def run():
        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            await register_premium_invoice_intent(
                session, payload=payload, user_id=7, chat_id=-1001, plan_code="group_1m", stars=100
            )
            sync.commit()

        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            await reserve_premium_invoice(
                session, payload=payload, user_id=7, chat_id=-1001, plan_code="group_1m", stars=100
            )
            sync.commit()

        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            with pytest.raises(ValueError):
                await reserve_premium_invoice(
                    session, payload=payload, user_id=7, chat_id=-1001, plan_code="group_1m", stars=100
                )

        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            _, replayed = await consume_premium_invoice(
                session,
                payload=payload,
                user_id=7,
                chat_id=-1001,
                plan_code="group_1m",
                stars=100,
                charge_id="charge-1",
            )
            assert replayed is False
            sync.commit()

        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            _, replayed = await consume_premium_invoice(
                session,
                payload=payload,
                user_id=7,
                chat_id=-1001,
                plan_code="group_1m",
                stars=100,
                charge_id="charge-1",
            )
            assert replayed is True

        with Session(engine) as sync:
            session = AsyncSessionAdapter(sync)
            with pytest.raises(ValueError):
                await consume_premium_invoice(
                    session,
                    payload=payload,
                    user_id=7,
                    chat_id=-1001,
                    plan_code="group_1m",
                    stars=100,
                    charge_id="charge-2",
                )

    asyncio.run(run())
    engine.dispose()


def test_store_ad_url_rejects_dangerous_schemes():
    from app.url_validation import validate_public_https_url

    for bad in (
        "javascript:alert(1)",
        "file:///etc/passwd",
        "http://127.0.0.1/admin",
        "https://127.0.0.1/admin",
        "https://user:pass@example.com/",
        "https://example.com:8443/",
    ):
        with pytest.raises(ValueError):
            validate_public_https_url(bad)

    assert validate_public_https_url("https://example.com/path") == "https://example.com/path"


def test_http_security_rejects_declared_oversized_body():
    from app.http_security import SecurityHTTPMiddleware

    async def app(scope, receive, send):
        raise AssertionError("Приложение не должно получить слишком большой запрос")

    middleware = SecurityHTTPMiddleware(app, max_body_bytes=64 * 1024)
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "path": "/api/test",
        "headers": [(b"content-length", str(70 * 1024).encode())],
    }
    asyncio.run(middleware(scope, receive, send))
    assert sent[0]["status"] == 413


def test_http_security_rejects_chunked_overflow():
    from app.http_security import SecurityHTTPMiddleware

    async def app(scope, receive, send):
        while True:
            message = await receive()
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = SecurityHTTPMiddleware(app, max_body_bytes=64 * 1024)
    sent = []
    chunks = [
        {"type": "http.request", "body": b"a" * 40_000, "more_body": True},
        {"type": "http.request", "body": b"b" * 40_000, "more_body": False},
    ]

    async def receive():
        return chunks.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(middleware({"type": "http", "path": "/api/test", "headers": []}, receive, send))
    assert sent[0]["status"] == 413


def test_http_security_adds_hardening_headers():
    from app.http_security import SecurityHTTPMiddleware

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = SecurityHTTPMiddleware(app)
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(middleware({"type": "http", "path": "/api/test", "headers": []}, receive, send))
    headers = dict(sent[0]["headers"])
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert headers[b"referrer-policy"] == b"no-referrer"
    assert headers[b"cache-control"] == b"no-store"
    assert b"frame-ancestors" in headers[b"content-security-policy"]
    assert headers[b"strict-transport-security"].startswith(b"max-age=")


def test_sentry_scrubber_removes_auth_and_query_secrets():
    from app.integrations.runtime import _scrub_sentry_event

    event = {
        "request": {
            "query_string": "token=super-secret",
            "headers": {
                "X-Telegram-Init-Data": "query_id=secret",
                "Authorization": "Bearer secret",
                "Cookie": "session=secret",
                "User-Agent": "test",
            },
            "data": {"password": "secret"},
        },
        "user": {"ip_address": "127.0.0.1", "email": "x@example.com", "id": "7"},
    }
    cleaned = _scrub_sentry_event(event)
    assert cleaned["request"]["query_string"] == "[скрыто]"
    assert cleaned["request"]["headers"]["X-Telegram-Init-Data"] == "[скрыто]"
    assert cleaned["request"]["headers"]["Authorization"] == "[скрыто]"
    assert cleaned["request"]["headers"]["Cookie"] == "[скрыто]"
    assert "data" not in cleaned["request"]
    assert "ip_address" not in cleaned["user"]
    assert "email" not in cleaned["user"]
    assert cleaned["user"]["id"] == "7"


def test_payment_handlers_have_runtime_serialization_for_sqlite():
    bot_source = (Path(__file__).resolve().parents[1] / "app" / "bot.py").read_text("utf-8")
    store_source = (Path(__file__).resolve().parents[1] / "app" / "store.py").read_text("utf-8")
    assert 'premium-precheckout:' in bot_source
    assert 'premium-recipient:' in bot_source
    assert 'store-payment-user:' in store_source
    assert "acquire_lock" in bot_source and "release_lock" in bot_source
    assert "acquire_lock" in store_source and "release_lock" in store_source


def test_production_settings_require_https(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("BOT_TOKEN", "123456:SECURITY_TEST_TOKEN")
    with pytest.raises(ValueError):
        Settings(WEBAPP_URL="http://example.com/panel", ADMIN_URL="https://example.com/admin", DEV_MODE=False)


def test_dev_mode_requires_long_secret(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("BOT_TOKEN", "123456:SECURITY_TEST_TOKEN")
    with pytest.raises(ValueError):
        Settings(DEV_MODE=True, DEV_ACCESS_TOKEN="short")
    settings = Settings(DEV_MODE=True, DEV_ACCESS_TOKEN="x" * 32)
    assert settings.dev_mode is True


def test_expired_lock_owner_cannot_release_new_owner_lock():
    import time as _time
    from app.integrations.runtime import IntegrationRuntime

    async def run():
        runtime = IntegrationRuntime()
        first_acquired = asyncio.Event()
        release_first = asyncio.Event()

        async def first_holder():
            assert await runtime.acquire_lock("payment", ttl=30)
            first_acquired.set()
            await release_first.wait()
            await runtime.release_lock("payment")

        first_task = asyncio.create_task(first_holder())
        await first_acquired.wait()

        redis_key = "lock:payment"
        old_expiry, old_token = runtime._memory_locks[redis_key]
        runtime._memory_locks[redis_key] = (_time.monotonic() - 1, old_token)

        assert await runtime.acquire_lock("payment", ttl=30)
        new_expiry, new_token = runtime._memory_locks[redis_key]
        assert new_token != old_token

        release_first.set()
        await first_task

        # Старый владелец не удалил блокировку нового владельца.
        assert runtime._memory_locks[redis_key][1] == new_token
        await runtime.release_lock("payment")
        assert redis_key not in runtime._memory_locks

    asyncio.run(run())
