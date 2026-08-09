from __future__ import annotations

from typing import Any, Awaitable, Callable


class RequestBodyTooLarge(Exception):
    pass


class SecurityHTTPMiddleware:
    """Минимальный ASGI-щит: лимит тела и безопасные HTTP-заголовки."""

    def __init__(self, app: Any, *, max_body_bytes: int = 10 * 1024 * 1024) -> None:
        self.app = app
        self.max_body_bytes = max(64 * 1024, int(max_body_bytes))

    async def __call__(self, scope: dict, receive: Callable[[], Awaitable[dict]], send: Callable[[dict], Awaitable[None]]) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_length = headers.get(b"content-length", b"")
        try:
            content_length = int(raw_length or 0)
        except ValueError:
            content_length = 0
        if content_length > self.max_body_bytes:
            await self._reject(send)
            return

        seen = 0
        response_started = False

        async def limited_receive() -> dict:
            nonlocal seen
            message = await receive()
            if message.get("type") == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_body_bytes:
                    raise RequestBodyTooLarge
            return message

        async def secure_send(message: dict) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
                output = list(message.get("headers", []))
                existing = {k.lower() for k, _ in output}
                additions = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"x-permitted-cross-domain-policies", b"none"),
                    (
                        b"content-security-policy",
                        b"frame-ancestors 'self' https://web.telegram.org https://*.telegram.org; base-uri 'self'; object-src 'none'; form-action 'self'",
                    ),
                ]
                path = str(scope.get("path") or "")
                if path.startswith("/api/") and b"cache-control" not in existing:
                    additions.append((b"cache-control", b"no-store"))
                # На продакшене AniGuard работает только через HTTPS. HSTS безопасно
                # игнорируется браузерами на обычном localhost при разработке.
                additions.append((b"strict-transport-security", b"max-age=31536000"))
                for item in additions:
                    if item[0] not in existing:
                        output.append(item)
                message["headers"] = output
            await send(message)

        try:
            await self.app(scope, limited_receive, secure_send)
        except RequestBodyTooLarge:
            if not response_started:
                await self._reject(send)

    @staticmethod
    async def _reject(send: Callable[[dict], Awaitable[None]]) -> None:
        body = 'Слишком большой запрос'.encode('utf-8')
        await send({
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
                (b"x-content-type-options", b"nosniff"),
            ],
        })
        await send({"type": "http.response.body", "body": body})
