"""
planner.py
Fast deterministic planner.
"""

from task import Task, TaskType
from utils.logger import get_logger

log = get_logger(__name__)


class Planner:

    async def plan(self, query: str):

        log.info("Planner started — %s", query)

        retrieve = Task(
            type=TaskType.RETRIEVE,
            description=f"Research: {query}",
            dependencies=[],
        )

        analyze = Task(
            type=TaskType.ANALYZE,
            description=f"Analyze information about: {query}",
            dependencies=[retrieve.id],
        )

        write = Task(
            type=TaskType.WRITE,
            description=f"Write final report about: {query}",
            dependencies=[analyze.id],
        )

        validate = Task(
            type=TaskType.VALIDATE,
            description="Validate final report",
            dependencies=[write.id],
        )

        tasks = [
            retrieve,
            analyze,
            write,
            validate,
        ]

        log.info("Planner created %d tasks", len(tasks))

        return tasks
