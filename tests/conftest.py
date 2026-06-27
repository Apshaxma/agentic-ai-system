"""
tests/conftest.py — pytest configuration.

Sets asyncio_mode to "auto" so every async test function is automatically
treated as an asyncio coroutine without needing @pytest.mark.asyncio on each.
"""
import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "asyncio: mark test as asyncio coroutine"
    )
