from __future__ import annotations

import asyncio
import logging
import secrets
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from app.config import get_settings
from app.integrations.retry import retry_async

logger = logging.getLogger(__name__)


def _scrub_sentry_event(event: dict[str, Any], hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """Не отправляет Telegram initData, DEV-секреты, cookie и подписанные URL в Sentry."""
    request = event.get("request")
    if isinstance(request, dict):
        request["query_string"] = "[скрыто]"
        headers = request.get("headers")
        if isinstance(headers, dict):
            sensitive = {
                "authorization",
                "cookie",
                "set-cookie",
                "x-telegram-init-data",
                "x-dev-access-token",
                "x-dev-user-id",
            }
            for key in list(headers):
                if str(key).casefold() in sensitive:
                    headers[key] = "[скрыто]"
        request.pop("data", None)
    user = event.get("user")
    if isinstance(user, dict):
        user.pop("ip_address", None)
        user.pop("email", None)
    return event

settings = get_settings()


class IntegrationRuntime:
    def __init__(self) -> None:
        self.redis: Any = None
        self.scheduler: Any = None
        self.started = False
        self._memory_cache: dict[str, tuple[float, str]] = {}
        self._memory_locks: dict[str, tuple[float, str]] = {}
        self._held_lock_tokens: dict[tuple[int, str], str] = {}
        self._memory_queues: dict[str, list[str]] = {}

    def init_sentry(self) -> None:
        if not settings.sentry_dsn:
            return
        try:
            import sentry_sdk
            sentry_sdk.init(
                dsn=settings.sentry_dsn,
                environment=settings.sentry_environment,
                traces_sample_rate=max(0.0, min(1.0, settings.sentry_traces_sample_rate)),
                send_default_pii=False,
                before_send=_scrub_sentry_event,
            )
        except Exception as exc:
            logger.warning("Sentry init failed: %s", exc)

    async def start(self) -> None:
        if self.started:
            return
        self.started = True
        self.init_sentry()
        await self._start_redis()
        from app.moderation_v2.worker import moderation_worker_pool
        await moderation_worker_pool.start()
        self._start_scheduler()

    async def _start_redis(self) -> None:
        if not settings.redis_url:
            return
        try:
            import redis.asyncio as redis
            client = redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)

            async def _ping() -> bool:
                return bool(await asyncio.wait_for(client.ping(), timeout=3))

            await retry_async(_ping)
            self.redis = client
            logger.info("Redis integration connected")
        except Exception as exc:
            self.redis = None
            logger.warning("Redis unavailable; in-memory fallbacks remain active: %s", exc)

    def _start_scheduler(self) -> None:
        try:
            from apscheduler.schedulers.asyncio import AsyncIOScheduler
            scheduler = AsyncIOScheduler(timezone="UTC")
            scheduler.add_job(self._cleanup_media_cache, "interval", hours=6, id="cleanup-media-cache", replace_existing=True)
            scheduler.add_job(self._world_tick, "interval", minutes=15, id="world-director-v55", replace_existing=True, max_instances=1, coalesce=True)
            scheduler.start()
            self.scheduler = scheduler
        except Exception as exc:
            logger.warning("APScheduler unavailable: %s", exc)

    async def _world_tick(self) -> None:
        try:
            from app.naruto_game.v55.director import world_director_v2
            await world_director_v2.tick()
        except Exception as exc:
            logger.warning("World director tick failed: %s", exc)

    async def _cleanup_media_cache(self) -> None:
        cache = Path("/tmp/aniguard_naruto_media")
        if not cache.exists():
            return
        now = asyncio.get_running_loop().time()
        for path in cache.glob("*"):
            try:
                # mtime is epoch, so only use age via os.stat against wall clock in thread.
                import time
                if time.time() - path.stat().st_mtime > 24 * 3600:
                    path.unlink(missing_ok=True)
            except Exception:
                continue

    async def stop(self) -> None:
        try:
            from app.moderation_v2.worker import moderation_worker_pool
            await moderation_worker_pool.stop()
        except Exception:
            pass
        if self.scheduler is not None:
            try:
                self.scheduler.shutdown(wait=False)
            except Exception:
                pass
            self.scheduler = None
        if self.redis is not None:
            try:
                await self.redis.aclose()
            except Exception:
                pass
            self.redis = None
        self.started = False

    async def cache_get(self, key: str) -> str | None:
        now = time.monotonic()
        if self.redis is not None:
            try:
                return await self.redis.get(key)
            except Exception:
                pass
        item = self._memory_cache.get(key)
        if not item:
            return None
        expires, value = item
        if expires and expires <= now:
            self._memory_cache.pop(key, None)
            return None
        return value

    async def cache_set(self, key: str, value: str, ttl: int = 60) -> None:
        ttl = max(1, int(ttl))
        if self.redis is not None:
            try:
                await self.redis.set(key, value, ex=ttl)
                return
            except Exception:
                pass
        self._memory_cache[key] = (time.monotonic() + ttl, value)

    async def rate_limit(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        limit = max(1, int(limit))
        window_seconds = max(1, int(window_seconds))
        redis_key = f"ratelimit:{key}"
        if self.redis is not None:
            try:
                value = int(await self.redis.incr(redis_key))
                if value == 1:
                    await self.redis.expire(redis_key, window_seconds)
                return value <= limit, value
            except Exception:
                pass
        raw = await self.cache_get(redis_key)
        count = int(raw or 0) + 1
        await self.cache_set(redis_key, str(count), ttl=window_seconds)
        return count <= limit, count

    async def queue_push(self, key: str, value: str, *, unique: bool = True, max_items: int = 500) -> int:
        redis_key = f"queue:{key}"
        value = str(value)
        if self.redis is not None:
            try:
                if unique:
                    existing = await self.redis.lrange(redis_key, 0, -1)
                    if value in existing:
                        return len(existing)
                await self.redis.rpush(redis_key, value)
                await self.redis.ltrim(redis_key, -max(1, int(max_items)), -1)
                return int(await self.redis.llen(redis_key))
            except Exception:
                pass
        queue = self._memory_queues.setdefault(redis_key, [])
        if not unique or value not in queue:
            queue.append(value)
        if len(queue) > max_items:
            del queue[:-max_items]
        return len(queue)

    async def queue_pop(self, key: str, *, exclude: str | None = None) -> str | None:
        redis_key = f"queue:{key}"
        if self.redis is not None:
            try:
                # Small matchmaking queues are scanned atomically enough for a single
                # bot process; a short distributed lock prevents duplicate pairing.
                lock_key = f"queue-pop:{key}"
                if not await self.acquire_lock(lock_key, ttl=3):
                    return None
                try:
                    values = await self.redis.lrange(redis_key, 0, -1)
                    for value in values:
                        if exclude is not None and value == str(exclude):
                            continue
                        await self.redis.lrem(redis_key, 1, value)
                        return str(value)
                    return None
                finally:
                    await self.release_lock(lock_key)
            except Exception:
                pass
        queue = self._memory_queues.setdefault(redis_key, [])
        for idx, value in enumerate(list(queue)):
            if exclude is not None and value == str(exclude):
                continue
            queue.pop(idx)
            return value
        return None

    async def queue_remove(self, key: str, value: str) -> None:
        redis_key = f"queue:{key}"
        value = str(value)
        if self.redis is not None:
            try:
                await self.redis.lrem(redis_key, 0, value)
            except Exception:
                pass
        queue = self._memory_queues.get(redis_key)
        if queue:
            self._memory_queues[redis_key] = [item for item in queue if item != value]

    async def queue_size(self, key: str) -> int:
        redis_key = f"queue:{key}"
        if self.redis is not None:
            try:
                return int(await self.redis.llen(redis_key))
            except Exception:
                pass
        return len(self._memory_queues.get(redis_key, []))

    @staticmethod
    def _task_identity() -> int:
        task = asyncio.current_task()
        return id(task) if task is not None else 0

    async def acquire_lock(self, key: str, *, ttl: int = 30) -> bool:
        ttl = max(1, int(ttl))
        redis_key = f"lock:{key}"
        token = secrets.token_urlsafe(24)
        holder_key = (self._task_identity(), redis_key)

        if self.redis is not None:
            try:
                acquired = bool(await self.redis.set(redis_key, token, ex=ttl, nx=True))
                if acquired:
                    self._held_lock_tokens[holder_key] = token
                return acquired
            except Exception:
                pass

        now = time.monotonic()
        current = self._memory_locks.get(redis_key)
        if current is not None:
            until, _current_token = current
            if until > now:
                return False
        self._memory_locks[redis_key] = (now + ttl, token)
        self._held_lock_tokens[holder_key] = token
        return True

    async def release_lock(self, key: str) -> None:
        redis_key = f"lock:{key}"
        holder_key = (self._task_identity(), redis_key)
        token = self._held_lock_tokens.pop(holder_key, None)
        if not token:
            # Никогда не снимаем блокировку, которой текущая задача не владеет.
            return

        if self.redis is not None:
            try:
                script = """
                if redis.call('get', KEYS[1]) == ARGV[1] then
                    return redis.call('del', KEYS[1])
                end
                return 0
                """
                await self.redis.eval(script, 1, redis_key, token)
            except Exception:
                pass

        current = self._memory_locks.get(redis_key)
        if current is not None and current[1] == token:
            self._memory_locks.pop(redis_key, None)


    async def health(self) -> dict[str, Any]:
        redis_ok = False
        if self.redis is not None:
            try:
                redis_ok = bool(await asyncio.wait_for(self.redis.ping(), timeout=1.5))
            except Exception:
                redis_ok = False
        return {
            "started": self.started,
            "redis_configured": bool(settings.redis_url),
            "redis_connected": redis_ok,
            "scheduler": bool(self.scheduler is not None),
            "sentry_configured": bool(settings.sentry_dsn),
            "memory_cache_items": len(self._memory_cache),
            "memory_locks": len(self._memory_locks),
            "memory_queues": sum(len(items) for items in self._memory_queues.values()),
        }


integration_runtime = IntegrationRuntime()
