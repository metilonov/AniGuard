from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Iterable

from app.config import get_settings
from app.integrations.moderation_intelligence import IntelligenceResult, intelligence_service

settings = get_settings()


@dataclass(slots=True)
class _Job:
    text: str
    blocked_words: tuple[str, ...]
    image_bytes: bytes | None
    future: asyncio.Future[IntelligenceResult]


class ModerationWorkerPool:
    """Bounded worker queue so OCR/ML never blocks Telegram update handlers directly."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[_Job] = asyncio.Queue(maxsize=max(8, settings.moderation_worker_queue_size))
        self.tasks: list[asyncio.Task[Any]] = []
        self.started = False

    async def start(self) -> None:
        if self.started:
            return
        self.started = True
        for index in range(max(1, settings.moderation_worker_count)):
            self.tasks.append(asyncio.create_task(self._worker(), name=f"moderation-worker-{index}"))

    async def stop(self) -> None:
        for task in self.tasks:
            task.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks.clear()
        self.started = False

    async def _worker(self) -> None:
        while True:
            job = await self.queue.get()
            try:
                result = await intelligence_service.analyze(
                    job.text,
                    blocked_words=job.blocked_words,
                    image_bytes=job.image_bytes,
                )
                if not job.future.done():
                    job.future.set_result(result)
            except Exception as exc:
                if not job.future.done():
                    job.future.set_exception(exc)
            finally:
                self.queue.task_done()

    async def analyze(self, text: str, *, blocked_words: Iterable[str] = (), image_bytes: bytes | None = None) -> IntelligenceResult:
        if not self.started:
            await self.start()
        loop = asyncio.get_running_loop()
        future: asyncio.Future[IntelligenceResult] = loop.create_future()
        job = _Job(text=text, blocked_words=tuple(blocked_words), image_bytes=image_bytes, future=future)
        try:
            await asyncio.wait_for(self.queue.put(job), timeout=0.2)
            return await asyncio.wait_for(future, timeout=max(2.0, settings.moderation_worker_timeout_seconds))
        except Exception:
            if not future.done():
                future.cancel()
            # Fail open, but still run the lightweight service path if possible.
            return await intelligence_service.analyze(text, blocked_words=blocked_words, image_bytes=None)


moderation_worker_pool = ModerationWorkerPool()
