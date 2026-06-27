"""
orchestrator.py — Orchestrator.

Reads a task list produced by the Planner and drives execution:
  - resolves dependency order via the batching utility
  - dispatches each task to the correct agent
  - streams progress via ExecutionState.queue
  - handles retries and marks tasks FAILED / SKIPPED appropriately
  - aggregates results so downstream tasks receive upstream context
"""

from __future__ import annotations

import asyncio

from agents.analyzer import AnalyzerAgent
from agents.retriever import RetrieverAgent
from agents.validator import ValidatorAgent
from agents.writer import WriterAgent
from config import settings
from task import Task, TaskStatus, TaskType
from utils.batching import build_batches
from utils.logger import get_logger
from utils.state import ExecutionState

log = get_logger(__name__)

# Agent registry — maps TaskType to a singleton agent instance.
_AGENT_MAP: dict[TaskType, RetrieverAgent | AnalyzerAgent | WriterAgent | ValidatorAgent] = {
    TaskType.RETRIEVE: RetrieverAgent(),
    TaskType.ANALYZE:  AnalyzerAgent(),
    TaskType.WRITE:    WriterAgent(),
    TaskType.VALIDATE: ValidatorAgent(),
}


class Orchestrator:
    """
    Drives the full pipeline: batching → dispatch → state updates → streaming.

    The orchestrator is intentionally stateless between requests; all mutable
    state lives in the injected `ExecutionState` instance.
    """

    def __init__(self, state: ExecutionState) -> None:
        self._state = state

    # ── Public entry point ────────────────────────────────────────────────────

    async def run(self) -> None:
        """
        Execute all tasks in dependency order.

        Emits progress strings to state.queue throughout execution.
        Calls state.finish() when complete.
        """
        state = self._state
        tasks = state.tasks

        await state.emit("🗂️  Tasks created. Building execution plan...")
        batches = build_batches(tasks, batch_size=settings.batch_size)
        await state.emit(f"📋  Execution plan: {len(batches)} batch(es) across {len(tasks)} task(s).")

        for batch_idx, batch in enumerate(batches, start=1):
            await state.emit(f"\n⚙️   Batch {batch_idx}/{len(batches)} starting ({len(batch)} task(s))...")

            # Skip tasks whose dependencies have failed.
            runnable, skipped = self._split_runnable(batch, state.failed_ids())
            for t in skipped:
                t.mark_skipped()
                await state.emit(f"⏭️   SKIPPED  [{t.type}] — {t.description[:60]} (dependency failed)")
                log.info("Task SKIPPED (dependency failed): %s", t.id[:8])

            if not runnable:
                continue

            # Execute the runnable tasks concurrently.
            await asyncio.gather(*(self._run_task(t) for t in runnable))

        await state.emit("\n✅  Pipeline complete.")
        log.info("Orchestrator finished all batches.")
        await state.finish()

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _run_task(self, task: Task) -> None:
        """
        Execute a single task, retry on failure, and update its state.
        """
        state = self._state
        agent = _AGENT_MAP[task.type]
        context = self._build_context(task)

        task.mark_running()
        await state.emit(f"🔄  RUNNING  [{task.type}] — {task.description[:60]}")
        log.info("Running task %s [%s]", task.id[:8], task.type)

        try:
            result = await agent.run(task, context=context)
            task.mark_success(result)
            await state.emit(f"✔️   SUCCESS  [{task.type}] — {task.description[:60]}")
            log.info("Task SUCCESS: %s", task.id[:8])
        except Exception as exc:
            # The retry decorator inside the agent has already exhausted its
            # attempts; we arrive here only on final failure.
            task.mark_failed(str(exc))
            await state.emit(
                f"❌  FAILED   [{task.type}] — {task.description[:60]}\n"
                f"    Reason: {exc}"
            )
            log.error("Task FAILED %s — %s", task.id[:8], exc)

    def _build_context(self, task: Task) -> str:
        """
        Aggregate the results of all successfully completed dependency tasks
        into a single context string passed to the agent.
        """
        parts: list[str] = []
        for dep_id in task.dependencies:
            dep = self._state.get_task_by_id(dep_id)
            if dep and dep.status == TaskStatus.SUCCESS and dep.result:
                parts.append(f"[{dep.type} — {dep.description[:40]}]\n{dep.result}")
        return "\n\n---\n\n".join(parts)

    @staticmethod
    def _split_runnable(
        batch: list[Task],
        failed_ids: set[str],
    ) -> tuple[list[Task], list[Task]]:
        """
        Separate a batch into (runnable, to_skip) based on dependency failures.
        """
        runnable: list[Task] = []
        skipped: list[Task] = []
        for t in batch:
            if any(dep_id in failed_ids for dep_id in t.dependencies):
                skipped.append(t)
            else:
                runnable.append(t)
        return runnable, skipped
