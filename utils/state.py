"""
utils/state.py — In-memory execution state shared between the orchestrator
and the streaming layer.

A single `ExecutionState` instance is created per /run request and passed
through by dependency injection.  It stores the task list and an async queue
that the streamer drains to produce Server-Sent Events.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Optional

from task import Task


@dataclass
class ExecutionState:
    """
    Mutable container that tracks all tasks and exposes a message queue.

    Attributes:
        tasks:    Ordered list of Task objects for the current request.
        queue:    Async queue through which progress messages are published.
        done:     Set to True once the orchestrator finishes all work.
    """
    tasks: list[Task] = field(default_factory=list)
    queue: asyncio.Queue[Optional[str]] = field(default_factory=asyncio.Queue)
    done: bool = False

    # ── Convenience helpers ───────────────────────────────────────────────────

    async def emit(self, message: str) -> None:
        """Put a progress message onto the queue for the streamer to consume."""
        await self.queue.put(message)

    async def finish(self) -> None:
        """Signal that the orchestrator has finished; sentinel None closes the stream."""
        self.done = True
        await self.queue.put(None)  # sentinel

    def get_task_by_id(self, task_id: str) -> Optional[Task]:
        """Look up a task by its id; returns None if not found."""
        return next((t for t in self.tasks if t.id == task_id), None)

    def failed_ids(self) -> set[str]:
        """Return the set of task ids that have reached FAILED status."""
        from task import TaskStatus
        return {t.id for t in self.tasks if t.status == TaskStatus.FAILED}

    def succeeded_ids(self) -> set[str]:
        """Return the set of task ids that have reached SUCCESS status."""
        from task import TaskStatus
        return {t.id for t in self.tasks if t.status == TaskStatus.SUCCESS}
