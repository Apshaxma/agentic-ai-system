"""
utils/batching.py — Manual, dependency-aware task batching.

The orchestrator calls `build_batches` once to obtain an ordered list of
batches. Each batch is a list of tasks that are safe to run concurrently:
  • all their dependencies are satisfied by earlier batches, and
  • they are independent of each other within the batch.
"""

from __future__ import annotations

from typing import Iterator

from task import Task
from utils.logger import get_logger

log = get_logger(__name__)


def build_batches(tasks: list[Task], batch_size: int = 3) -> list[list[Task]]:
    """
    Topologically sort *tasks* and split them into dependency-safe batches.

    Algorithm:
        1. Assign each task a *level* (longest dependency chain to a root).
        2. Group tasks that share the same level.
        3. Chunk each level group into sub-lists of at most *batch_size*.

    Args:
        tasks:      Flat list of Task objects (order irrelevant on input).
        batch_size: Maximum number of tasks to execute concurrently.

    Returns:
        An ordered list of batches.  Batches at index *i* must complete before
        index *i+1* starts.
    """
    # Build a quick lookup by id.
    by_id: dict[str, Task] = {t.id: t for t in tasks}

    # Compute the depth level of every task via memoised recursion.
    levels: dict[str, int] = {}

    def level_of(task_id: str) -> int:
        if task_id in levels:
            return levels[task_id]
        t = by_id[task_id]
        if not t.dependencies:
            levels[task_id] = 0
        else:
            levels[task_id] = 1 + max(level_of(dep) for dep in t.dependencies)
        return levels[task_id]

    for t in tasks:
        level_of(t.id)

    max_level = max(levels.values(), default=0)

    batches: list[list[Task]] = []
    for lvl in range(max_level + 1):
        same_level = [t for t in tasks if levels[t.id] == lvl]
        # Chunk into sub-batches respecting batch_size.
        for chunk in _chunks(same_level, batch_size):
            batches.append(chunk)
            log.debug("Batch %d: %s", len(batches), [t.id[:8] for t in chunk])

    return batches


def _chunks(items: list[Task], size: int) -> Iterator[list[Task]]:
    """Yield successive *size*-sized chunks from *items*."""
    for i in range(0, len(items), size):
        yield items[i : i + size]
