from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable

from app.config import get_settings
from app.integrations.retry import retry_async

logger = logging.getLogger(__name__)
settings = get_settings()


class IntegrationRuntime:
    def __init__(self) -> None:
        self.redis: Any = None
        self.scheduler: Any = None
        self.started = False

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
            )
        except Exception as exc:
            logger.warning("Sentry init failed: %s", exc)

    async def start(self) -> None:
        if self.started:
            return
        self.started = True
        self.init_sentry()
        await self._start_redis()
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
            scheduler.start()
            self.scheduler = scheduler
        except Exception as exc:
            logger.warning("APScheduler unavailable: %s", exc)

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
        if self.redis is None:
            return None
        try:
            return await self.redis.get(key)
        except Exception:
            return None

    async def cache_set(self, key: str, value: str, ttl: int = 60) -> None:
        if self.redis is None:
            return
        try:
            await self.redis.set(key, value, ex=max(1, int(ttl)))
        except Exception:
            pass


integration_runtime = IntegrationRuntime()
