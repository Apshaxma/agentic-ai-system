"""Completion-driven DAG execution independent of the HTTP application."""

from __future__ import annotations

import asyncio
import time
from typing import Literal
from uuid import UUID

from pydantic import ValidationError

from agents.base import Agent, ProviderResponseError, Registry, RetryableError, Tool, ToolInput
from task import (
    AgentInput,
    AgentOutput,
    RetryPolicy,
    RunRecord,
    RunStatus,
    TaskRecord,
    TaskSpec,
    Workflow,
)
from task import TaskStatus as State
from utils.graph import topological_order
from utils.logger import logger
from utils.state import Store


class CapacityError(Exception):
    """The local engine already has its configured number of live runs."""


class Orchestrator:
    def __init__(
        self,
        store: Store,
        agents: Registry[Agent],
        tools: Registry[Tool],
        *,
        concurrency: int,
        max_live_runs: int,
        runtime_key: str,
    ) -> None:
        if not 1 <= concurrency <= 32 or not 1 <= max_live_runs <= 64:
            raise ValueError("Invalid global concurrency or admission limit")
        self.store = store
        self.agents = agents
        self.tools = tools
        self.slots = asyncio.Semaphore(concurrency)
        self.max_live_runs = max_live_runs
        self.runtime_key = runtime_key
        self.runners: dict[str, asyncio.Task[None]] = {}
        self.wakes: dict[str, asyncio.Event] = {}

    def submit(self, workflow: Workflow, policy: RetryPolicy, concurrency: int) -> RunRecord:
        if not 1 <= concurrency <= 32:
            raise ValueError("Run concurrency must be between 1 and 32")
        self._validate(workflow)
        if sum(1 for _ in self.store.unfinished()) >= self.max_live_runs:
            raise CapacityError
        run = self.store.create(workflow, policy, concurrency, self.runtime_key)
        self._start(run.id)
        return run

    def _validate(self, workflow: Workflow) -> tuple[TaskSpec, ...]:
        ordered = topological_order(workflow)
        for spec in ordered:
            if spec.kind == "agent":
                self.agents.get(spec.handler)
            else:
                self.tools.get(spec.handler)
                if not spec.dependencies or spec.source is not None:
                    raise ValueError(
                        "A tool requires an upstream result and cannot receive source text directly"
                    )
        return ordered

    def recover(self) -> None:
        for run_id in self.store.unfinished():
            run = self.store.run(run_id)
            if run.runtime_key == self.runtime_key:
                self._start(run_id)
            else:
                logger.warning(
                    "Run %s is paused because the provider configuration changed", run_id
                )

    def decide(self, run_id: str, task_id: str, decision: Literal["approved", "denied"]) -> None:
        if self.store.run(run_id).runtime_key != self.runtime_key:
            raise ValueError(
                "Restore the original provider configuration and engine version before resuming"
            )
        self.store.decide(run_id, task_id, decision)
        self._start(run_id)

    def cancel(self, run_id: str) -> None:
        if self.store.run(run_id).status.terminal:
            raise ValueError("Run is already terminal")
        self.store.end(run_id, RunStatus.CANCELLED, "user_cancelled")
        job = self.runners.get(run_id)
        if job is not None:
            job.cancel()

    async def close(self) -> None:
        """Stop running coroutines on shutdown and leave recoverable checkpoints."""
        jobs = tuple(self.runners.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)

    def _start(self, run_id: str) -> None:
        existing = self.runners.get(run_id)
        if existing is not None and not existing.done():
            self.wakes[run_id].set()
            return
        wake = asyncio.Event()
        self.wakes[run_id] = wake
        job = asyncio.create_task(self._drive(run_id, wake), name=f"run:{run_id}")
        self.runners[run_id] = job
        job.add_done_callback(lambda done: self._retire(run_id, done))

    def _retire(self, run_id: str, job: asyncio.Task[None]) -> None:
        if self.runners.get(run_id) is job:
            del self.runners[run_id]
            del self.wakes[run_id]
        if not job.cancelled() and job.exception() is not None:
            logger.error("Could not persist an engine failure for run %s", run_id)

    async def _drive(self, run_id: str, wake: asyncio.Event) -> None:
        jobs: dict[str, asyncio.Task[None]] = {}
        try:
            run = self.store.run(run_id)
            ordered = self._validate(run.workflow)
            initial = self.store.tasks(run_id)
            for spec in ordered:
                checkpoint = initial[spec.id]
                if checkpoint.status != State.RUNNING:
                    continue
                policy = spec.policy or run.policy
                if spec.kind == "tool" and self.tools.get(spec.handler).requires_approval:
                    self.store.change(
                        run_id,
                        checkpoint,
                        State.FAILED,
                        "task_interrupted",
                        handler=spec.handler,
                        error="tool_outcome_unknown",
                    )
                elif checkpoint.attempts >= policy.attempts:
                    self.store.change(
                        run_id,
                        checkpoint,
                        State.FAILED,
                        "task_interrupted",
                        handler=spec.handler,
                        error="attempt_budget_exhausted",
                    )
                else:
                    self.store.change(
                        run_id,
                        checkpoint,
                        State.RETRY_WAIT,
                        "task_interrupted",
                        handler=spec.handler,
                        retry_at=time.time(),
                        error="attempt_interrupted",
                    )

            self.store.set_run(run_id, RunStatus.RUNNING)
            while True:
                wake.clear()
                for node, job in tuple(jobs.items()):
                    if job.done():
                        del jobs[node]
                        if job.cancelled():
                            # The driver is still alive. A handler cancelled itself.
                            record = self.store.tasks(run_id)[node]
                            spec = next(item for item in ordered if item.id == node)
                            self.store.change(
                                run_id,
                                record,
                                State.FAILED,
                                "attempt_failed",
                                handler=spec.handler,
                                error="tool_outcome_unknown"
                                if spec.kind == "tool"
                                else "handler_cancelled",
                            )
                        else:
                            job.result()

                records = self.store.tasks(run_id)
                retry_at: list[float] = []
                for spec in ordered:
                    record = records[spec.id]
                    if (
                        record.status.terminal
                        or record.status == State.WAITING_APPROVAL
                        or spec.id in jobs
                    ):
                        continue
                    parents = [records[parent] for parent in spec.dependencies]
                    if any(
                        parent.status.terminal and parent.status != State.SUCCEEDED
                        for parent in parents
                    ):
                        records[spec.id] = self.store.change(
                            run_id,
                            record,
                            State.SKIPPED,
                            "task_skipped",
                            handler=spec.handler,
                            error="prerequisite_failed",
                        )
                        continue
                    if any(parent.status != State.SUCCEEDED for parent in parents):
                        continue
                    if record.retry_at is not None and record.retry_at > time.time():
                        retry_at.append(record.retry_at)
                        continue
                    if spec.kind == "tool":
                        tool = self.tools.get(spec.handler)
                        if tool.requires_approval and record.approval is None:
                            records[spec.id] = self.store.change(
                                run_id,
                                record,
                                State.WAITING_APPROVAL,
                                "approval_requested",
                                handler=spec.handler,
                            )
                            continue
                    if len(jobs) < run.concurrency:
                        jobs[spec.id] = asyncio.create_task(
                            self._attempt(run, spec, record, parents)
                        )

                if all(record.status.terminal for record in records.values()):
                    status = (
                        RunStatus.SUCCEEDED
                        if all(record.status == State.SUCCEEDED for record in records.values())
                        else RunStatus.FAILED
                    )
                    self.store.set_run(run_id, status)
                    return
                if not jobs and not retry_at:
                    if any(record.status == State.WAITING_APPROVAL for record in records.values()):
                        self.store.set_run(run_id, RunStatus.WAITING_APPROVAL)
                        return
                    raise RuntimeError("A validated workflow stopped making progress")

                signal = asyncio.create_task(wake.wait())
                timeout = max(0, min(retry_at) - time.time()) if retry_at else None
                try:
                    await asyncio.wait(
                        [signal, *jobs.values()],
                        timeout=timeout,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                finally:
                    signal.cancel()
                    await asyncio.gather(signal, return_exceptions=True)
        except Exception:
            logger.error("Engine execution failed for run %s", run_id)
            self.store.end(run_id, RunStatus.FAILED, "engine_error")
        finally:
            for job in jobs.values():
                job.cancel()
            await asyncio.gather(*jobs.values(), return_exceptions=True)

    async def _attempt(
        self,
        run: RunRecord,
        spec: TaskSpec,
        checkpoint: TaskRecord,
        parents: list[TaskRecord],
    ) -> None:
        policy = spec.policy or run.policy
        async with self.slots:
            checkpoint = self.store.change(
                run.id,
                checkpoint,
                State.RUNNING,
                "attempt_started",
                handler=spec.handler,
                attempts=checkpoint.attempts + 1,
                retry_at=None,
                error=None,
                latency_ms=None,
            )
            started = time.perf_counter()
            try:
                async with asyncio.timeout(policy.timeout):
                    output = await self._invoke(run, spec, parents)
            except TimeoutError:
                error, retryable = "attempt_timeout", True
            except RetryableError:
                error, retryable = "transient_failure", True
            except (ValidationError, ProviderResponseError):
                error, retryable = "invalid_or_rejected_response", False
            except Exception:
                error, retryable = "handler_error", False
            else:
                self.store.change(
                    run.id,
                    checkpoint,
                    State.SUCCEEDED,
                    "attempt_succeeded",
                    handler=spec.handler,
                    output=output,
                    latency_ms=self._elapsed(started),
                )
                return

            sensitive = spec.kind == "tool" and self.tools.get(spec.handler).requires_approval
            if sensitive:
                error = "tool_outcome_unknown"
            if retryable and not sensitive and checkpoint.attempts < policy.attempts:
                self.store.change(
                    run.id,
                    checkpoint,
                    State.RETRY_WAIT,
                    "retry_scheduled",
                    handler=spec.handler,
                    error=error,
                    retry_at=time.time() + policy.delay(checkpoint.attempts),
                    latency_ms=self._elapsed(started),
                )
            else:
                self.store.change(
                    run.id,
                    checkpoint,
                    State.FAILED,
                    "attempt_failed",
                    handler=spec.handler,
                    error=error,
                    latency_ms=self._elapsed(started),
                )

    async def _invoke(
        self,
        run: RunRecord,
        spec: TaskSpec,
        parents: list[TaskRecord],
    ) -> AgentOutput:
        outputs = {record.id: record.output for record in parents if record.output is not None}
        if spec.kind == "tool":
            result = await self.tools.get(spec.handler).run(
                ToolInput(
                    run_id=UUID(run.id),
                    task_id=spec.id,
                    text=outputs[spec.dependencies[0]].text,
                )
            )
        else:
            result = await self.agents.get(spec.handler).run(
                AgentInput(
                    task_id=spec.id,
                    query=run.workflow.query,
                    instruction=spec.description,
                    source=spec.source,
                    dependencies=outputs,
                )
            )
        # Revalidate even if an extension returns a forged model via model_construct.
        data = result.model_dump() if isinstance(result, AgentOutput) else result
        return AgentOutput.model_validate(data)

    @staticmethod
    def _elapsed(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 3)
