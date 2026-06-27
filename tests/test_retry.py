"""
tests/test_retry.py — Unit tests for the exponential-backoff retry decorator.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from utils.retry import async_retry


@pytest.mark.asyncio
async def test_succeeds_on_first_attempt():
    """A function that never fails should return immediately."""
    mock = AsyncMock(return_value="ok")

    @async_retry(max_attempts=3, base_delay=0.0)
    async def fn(**kwargs):
        return await mock()

    result = await fn()
    assert result == "ok"
    assert mock.call_count == 1


@pytest.mark.asyncio
async def test_retries_on_failure_then_succeeds():
    """Should retry after failure and succeed on the 2nd attempt."""
    call_count = 0

    @async_retry(max_attempts=3, base_delay=0.0)
    async def flaky(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 2:
            raise RuntimeError("transient")
        return "recovered"

    result = await flaky()
    assert result == "recovered"
    assert call_count == 2


@pytest.mark.asyncio
async def test_raises_after_max_attempts():
    """Should raise the last exception after exhausting all attempts."""
    @async_retry(max_attempts=3, base_delay=0.0)
    async def always_fails(**kwargs):
        raise ValueError("permanent error")

    with pytest.raises(ValueError, match="permanent error"):
        await always_fails()


@pytest.mark.asyncio
async def test_attempt_kwarg_is_injected():
    """The _attempt kwarg should increment with each retry."""
    attempts_seen = []

    @async_retry(max_attempts=3, base_delay=0.0)
    async def record_attempt(**kwargs):
        attempts_seen.append(kwargs.get("_attempt"))
        if kwargs.get("_attempt", 1) < 3:
            raise RuntimeError("not yet")
        return "done"

    await record_attempt()
    assert attempts_seen == [1, 2, 3]


@pytest.mark.asyncio
async def test_only_retries_specified_exceptions():
    """Exceptions not in the `exceptions` tuple should propagate immediately."""
    call_count = 0

    @async_retry(max_attempts=3, base_delay=0.0, exceptions=(TimeoutError,))
    async def specific(**kwargs):
        nonlocal call_count
        call_count += 1
        raise ValueError("not retried")

    with pytest.raises(ValueError):
        await specific()

    # Should only have been called once because ValueError is not in exceptions.
    assert call_count == 1
