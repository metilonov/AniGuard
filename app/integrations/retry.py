from __future__ import annotations

from typing import Any, Awaitable, Callable, TypeVar

T = TypeVar("T")


async def retry_async(operation: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
    """Tenacity-backed retry wrapper for transient external calls."""
    try:
        from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential_jitter

        @retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential_jitter(initial=0.25, max=3.0),
            retry=retry_if_exception_type((TimeoutError, ConnectionError, OSError)),
            reraise=True,
        )
        async def wrapped() -> T:
            return await operation(*args, **kwargs)

        return await wrapped()
    except ImportError:
        return await operation(*args, **kwargs)
