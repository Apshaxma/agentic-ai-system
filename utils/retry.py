"""
utils/retry.py — Exponential-backoff retry decorator for async coroutines.

Usage:
    from utils.retry import async_retry

    @async_retry(max_attempts=3, base_delay=1.0)
    async def flaky_call():
        ...
"""

import asyncio
import functools
from typing import Any, Callable, Type

from utils.logger import get_logger

log = get_logger(__name__)


def async_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    """
    Decorator that retries an async function with exponential back-off.

    Args:
        max_attempts: Maximum number of total attempts (including the first).
        base_delay:   Initial sleep in seconds; doubles after each failure.
        exceptions:   Tuple of exception types that trigger a retry.

    The decorated function receives an injected keyword argument ``_attempt``
    (int, 1-based) so callers can inspect the current attempt count if needed.
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            delay = base_delay
            last_exc: Exception | None = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs, _attempt=attempt)
                except exceptions as exc:
                    last_exc = exc
                    if attempt < max_attempts:
                        log.warning(
                            "Retry %d/%d for %s — %s — sleeping %.1fs",
                            attempt,
                            max_attempts,
                            func.__name__,
                            exc,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        delay *= 2
                    else:
                        log.error(
                            "All %d attempts exhausted for %s — %s",
                            max_attempts,
                            func.__name__,
                            exc,
                        )

            raise last_exc  # type: ignore[misc]

        return wrapper

    return decorator
