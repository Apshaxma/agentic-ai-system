"""
streamer.py — Async Server-Sent Events (SSE) generator.
"""

from __future__ import annotations

from typing import AsyncIterator

from utils.state import ExecutionState
from utils.logger import get_logger

log = get_logger(__name__)


async def event_stream(state: ExecutionState) -> AsyncIterator[str]:
    """
    Stream messages until the orchestrator signals completion.
    """

    while True:
        message = await state.queue.get()

        if message is None:
            yield "data: [DONE]\n\n"
            log.info("SSE stream closed.")
            break

        safe = message.replace("\n", " | ")

        yield f"data: {safe}\n\n"

        state.queue.task_done()
