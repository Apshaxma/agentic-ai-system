"""Replayable, non-destructive SSE reads from the committed event journal."""

import asyncio
import time
from collections.abc import AsyncIterator

from utils.state import Store


async def event_stream(
    store: Store,
    run_id: str,
    after: int,
    *,
    heartbeat: float = 10.0,
    poll: float = 0.2,
) -> AsyncIterator[str]:
    last_frame = time.monotonic()
    yield "retry: 1000\n\n"
    while True:
        batch = store.events(run_id, after)
        for event in batch:
            after = event.id
            yield f"id: {event.id}\nevent: update\ndata: {event.model_dump_json()}\n\n"
        if batch:
            last_frame = time.monotonic()
            continue
        if store.run(run_id).status.terminal:
            yield "event: end\ndata: {}\n\n"
            return
        if time.monotonic() - last_frame >= heartbeat:
            yield ": keep-alive\n\n"
            last_frame = time.monotonic()
        await asyncio.sleep(poll)
