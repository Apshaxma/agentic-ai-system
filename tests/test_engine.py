import asyncio
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from filelock import Timeout

from agents.base import Registry, RetryableError
from orchestrator import CapacityError, Orchestrator
from task import AgentOutput, RetryPolicy, RunStatus, TaskRecord, TaskSpec, TaskStatus
from tests.test_planner import graph, node
from utils.state import Store


class Agent:
    def __init__(self, fn):
        self.fn = fn

    async def run(self, request):
        return await self.fn(request)


class Export:
    requires_approval = True
    action = "test export"

    def __init__(self, fn):
        self.fn = fn

    async def run(self, request):
        return await self.fn(request)


def manager(store, fn, *, tool=None, slots=2, maximum=3, key="test"):
    agents, tools = Registry(), Registry()
    agents.register("worker", Agent(fn))
    if tool is not None:
        tools.register("export", tool)
    return Orchestrator(
        store, agents, tools, concurrency=slots, max_live_runs=maximum, runtime_key=key
    )


@asynccontextmanager
async def running(path, fn, **kwargs):
    store = Store(path)
    engine = manager(store, fn, **kwargs)
    try:
        yield engine, store
    finally:
        await engine.close()
        store.close()


async def eventually(predicate: Callable[[], bool]):
    async with asyncio.timeout(4):
        while not predicate():
            await asyncio.sleep(0.002)


async def completed(store, run_id):
    await eventually(lambda: store.run(run_id).status.terminal)
    return store.tasks(run_id)


def event_list(store, run_id, kind):
    return [event for event in store.events(run_id, 0) if event.kind == kind]


async def test_dynamic_readiness_and_cross_run_semaphore(tmp_path):
    slow_started = asyncio.Event()
    slow_release = asyncio.Event()
    child_started = asyncio.Event()
    active = peak = 0
    inputs = []

    async def work(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            if request.task_id == "slow":
                slow_started.set()
                await slow_release.wait()
            if request.task_id == "child":
                inputs.append(request.dependencies)
                child_started.set()
            return AgentOutput(text=request.task_id)
        finally:
            active -= 1

    async with running(tmp_path, work) as (engine, store):
        first = engine.submit(
            graph(node("slow"), node("fast"), node("child", "fast")), RetryPolicy(), 2
        )
        second = engine.submit(graph(node("other")), RetryPolicy(), 1)
        await asyncio.wait_for(slow_started.wait(), 2)
        await asyncio.wait_for(child_started.wait(), 2)
        assert inputs == [{"fast": AgentOutput(text="fast")}]
        assert store.tasks(first.id)["slow"].status == TaskStatus.RUNNING
        assert peak == 2
        slow_release.set()
        await completed(store, first.id)
        await completed(store, second.id)


async def test_retry_backoff_releases_slot_and_records_deadline(tmp_path):
    calls = []

    async def work(request):
        calls.append(request.task_id)
        if request.task_id == "flaky" and calls.count("flaky") == 1:
            raise RetryableError("private upstream error")
        return AgentOutput(text=request.task_id)

    policy = RetryPolicy(attempts=3, base_delay=0.04, max_delay=0.11)
    async with running(tmp_path, work, slots=1) as (engine, store):
        run = engine.submit(graph(node("flaky"), node("independent")), policy, 1)
        tasks = await completed(store, run.id)
        assert calls == ["flaky", "independent", "flaky"]
        assert tasks["flaky"].attempts == 2
        [retry] = event_list(store, run.id, "retry_scheduled")
        starts = event_list(store, run.id, "attempt_started")
        assert retry.detail["error"] == "transient_failure"
        assert retry.detail["retry_at"] == pytest.approx(retry.at + 0.04, abs=0.01)
        assert starts[-1].at >= retry.detail["retry_at"]
        assert [policy.delay(i) for i in (1, 2, 3, 4)] == [0.04, 0.08, 0.11, 0.11]
        assert "private upstream error" not in str(store.events(run.id, 0))


async def test_timeout_exhaustion_skips_descendants_and_isolates_sibling(tmp_path):
    async def work(request):
        if request.task_id == "outage":
            await asyncio.Event().wait()
        return AgentOutput(text=request.task_id)

    async with running(tmp_path, work) as (engine, store):
        plan = graph(
            node("final", "child"), node("outage"), node("child", "outage"), node("healthy")
        )
        run = engine.submit(plan, RetryPolicy(attempts=2, timeout=0.018, base_delay=0), 2)
        tasks = await completed(store, run.id)
        assert store.run(run.id).status == RunStatus.FAILED
        assert tasks["outage"].attempts == 2
        assert tasks["outage"].error == "attempt_timeout"
        assert tasks["child"].status == tasks["final"].status == TaskStatus.SKIPPED
        assert tasks["healthy"].status == TaskStatus.SUCCEEDED


async def test_output_revalidation_and_unexpected_errors_fail_fast(tmp_path):
    async def work(request):
        if request.task_id == "forged":
            return AgentOutput.model_construct(text="x" * 12_001)
        raise RuntimeError("private traceback message")

    async with running(tmp_path, work) as (engine, store):
        run = engine.submit(graph(node("forged"), node("invalid")), RetryPolicy(), 2)
        tasks = await completed(store, run.id)
        assert tasks["forged"].error == "invalid_or_rejected_response"
        assert tasks["invalid"].error == "handler_error"
        assert all(record.attempts == 1 for record in tasks.values())


async def test_explicit_cancellation_interrupts_active_work(tmp_path):
    stopped = asyncio.Event()

    async def work(_request):
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async with running(tmp_path, work, slots=1) as (engine, store):
        run = engine.submit(graph(node("first"), node("second")), RetryPolicy(), 2)
        await eventually(lambda: store.tasks(run.id)["first"].status == TaskStatus.RUNNING)
        engine.cancel(run.id)
        await asyncio.wait_for(stopped.wait(), 2)
        assert store.run(run.id).status == RunStatus.CANCELLED
        assert all(task.status == TaskStatus.CANCELLED for task in store.tasks(run.id).values())
        with pytest.raises(ValueError, match="terminal"):
            engine.cancel(run.id)


async def test_restart_preserves_results_and_resumes_interrupted_attempt(tmp_path):
    calls = []

    async def interrupted(request):
        calls.append(request.task_id)
        if request.task_id == "interrupted":
            await asyncio.Event().wait()
        return AgentOutput(text="saved")

    async with running(tmp_path, interrupted) as (engine, store):
        run = engine.submit(graph(node("done"), node("interrupted", "done")), RetryPolicy(), 2)
        await eventually(lambda: store.tasks(run.id)["interrupted"].status == TaskStatus.RUNNING)
        before = store.events(run.id, 0)

    async def recovered(request):
        calls.append(request.task_id)
        assert request.dependencies["done"].text == "saved"
        return AgentOutput(text="resumed")

    async with running(tmp_path, recovered) as (engine, store):
        engine.recover()
        tasks = await completed(store, run.id)
        assert store.events(run.id, 0)[: len(before)] == before
        assert event_list(store, run.id, "task_interrupted")[0].status == TaskStatus.RETRY_WAIT
        assert tasks["interrupted"].attempts == 2
        assert tasks["interrupted"].output.text == "resumed"
        assert calls == ["done", "interrupted", "interrupted"]


async def test_recovery_respects_retry_deadlines_and_exhausted_budgets(tmp_path):
    async def success(request):
        return AgentOutput(text=request.task_id)

    async with running(tmp_path, success) as (engine, store):
        workflow = graph(node("spent"), node("delayed"))
        run = store.create(workflow, RetryPolicy(attempts=2), 2, "test")
        items = store.tasks(run.id)
        store.change(run.id, items["spent"], TaskStatus.RUNNING, "attempt_started", attempts=2)
        delayed = store.change(
            run.id, items["delayed"], TaskStatus.RUNNING, "attempt_started", attempts=1
        )
        deadline = time.time() + 0.06
        store.change(run.id, delayed, TaskStatus.RETRY_WAIT, "retry_scheduled", retry_at=deadline)
        engine.recover()
        tasks = await completed(store, run.id)
        assert tasks["spent"].error == "attempt_budget_exhausted"
        assert tasks["delayed"].status == TaskStatus.SUCCEEDED
        assert event_list(store, run.id, "attempt_started")[-1].at >= deadline


async def test_approval_is_persistent_and_running_tool_rejects_late_denial(tmp_path):
    exported = asyncio.Event()
    observed = []

    async def work(_request):
        return AgentOutput(text="<script>tool command</script>")

    async def export(request):
        observed.append(request)
        await exported.wait()
        return AgentOutput(text="artifact saved")

    spec = TaskSpec(
        id="out", handler="export", kind="tool", description="Export", dependencies=("make",)
    )
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        run = engine.submit(graph(node("make"), spec), RetryPolicy(), 2)
        await eventually(lambda: store.run(run.id).status == RunStatus.WAITING_APPROVAL)
        assert observed == []

    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        engine.recover()
        engine.decide(run.id, "out", "approved")
        await eventually(lambda: store.tasks(run.id)["out"].status == TaskStatus.RUNNING)
        assert observed[0].text == "<script>tool command</script>"
        with pytest.raises(ValueError, match="not waiting"):
            engine.decide(run.id, "out", "denied")
        exported.set()
        tasks = await completed(store, run.id)
        assert tasks["out"].approval == "approved"
        assert tasks["out"].status == TaskStatus.SUCCEEDED


async def test_interrupted_sensitive_tool_is_never_replayed(tmp_path):
    calls = 0

    async def work(_request):
        return AgentOutput(text="report")

    async def export(_request):
        nonlocal calls
        calls += 1
        await asyncio.Event().wait()

    spec = TaskSpec(
        id="out", handler="export", kind="tool", description="Export", dependencies=("make",)
    )
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        run = engine.submit(graph(node("make"), spec), RetryPolicy(), 2)
        await eventually(lambda: store.tasks(run.id)["out"].status == TaskStatus.WAITING_APPROVAL)
        engine.decide(run.id, "out", "approved")
        await eventually(lambda: store.tasks(run.id)["out"].status == TaskStatus.RUNNING)

    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        engine.recover()
        tasks = await completed(store, run.id)
        assert calls == 1
        assert tasks["out"].error == "tool_outcome_unknown"


async def test_sensitive_tool_transient_failure_never_retries(tmp_path):
    async def work(_request):
        return AgentOutput(text="report")

    async def export(_request):
        raise RetryableError("uncertain side effect")

    spec = TaskSpec(
        id="out", handler="export", kind="tool", description="Export", dependencies=("make",)
    )
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        run = engine.submit(graph(node("make"), spec), RetryPolicy(), 2)
        await eventually(lambda: store.tasks(run.id)["out"].status == TaskStatus.WAITING_APPROVAL)
        engine.decide(run.id, "out", "approved")
        tasks = await completed(store, run.id)
        assert tasks["out"].attempts == 1
        assert tasks["out"].error == "tool_outcome_unknown"


async def test_bounds_provider_mismatch_and_invalid_extensions(tmp_path):
    async def work(_request):
        await asyncio.Event().wait()

    async with running(tmp_path, work, maximum=1) as (engine, store):
        with pytest.raises(ValueError, match="concurrency"):
            engine.submit(graph(node("make")), RetryPolicy(), 0)
        with pytest.raises(ValueError, match="not registered"):
            engine.submit(
                graph(TaskSpec(id="make", handler="unknown", description="Example")),
                RetryPolicy(),
                1,
            )
        run = engine.submit(graph(node("make")), RetryPolicy(), 1)
        with pytest.raises(CapacityError):
            engine.submit(graph(node("make")), RetryPolicy(), 1)

    async with running(tmp_path, work, key="changed") as (engine, store):
        engine.recover()
        assert not engine.runners
        assert not store.run(run.id).status.terminal
        with pytest.raises(ValueError, match="original provider"):
            engine.decide(run.id, "make", "approved")
        engine.cancel(run.id)


def test_store_rejects_second_owner_illegal_transition_and_stale_write(tmp_path: Path):
    store = Store(tmp_path)
    try:
        with pytest.raises(Timeout):
            Store(tmp_path)
        run = store.create(graph(node("make")), RetryPolicy(), 1, "test")
        draft = TaskRecord(id="make")
        with pytest.raises(ValueError, match="Invalid transition"):
            store.change(run.id, draft, TaskStatus.SUCCEEDED, "impossible")
        store.change(run.id, draft, TaskStatus.RUNNING, "attempt_started")
        with pytest.raises(ValueError, match="Stale"):
            store.change(run.id, draft, TaskStatus.RUNNING, "attempt_started")
        assert [event.kind for event in store.events(run.id, 0)] == [
            "run_created",
            "attempt_started",
        ]
    finally:
        store.close()


async def test_self_cancelled_handler_settles_run_and_preserves_sibling(tmp_path):
    async def work(request):
        if request.task_id == "stopped":
            raise asyncio.CancelledError
        return AgentOutput(text="finished")

    async with running(tmp_path, work) as (engine, store):
        run = engine.submit(
            graph(node("stopped"), node("child", "stopped"), node("other")), RetryPolicy(), 2
        )
        await engine.runners[run.id]
        tasks = store.tasks(run.id)
        assert store.run(run.id).status == RunStatus.FAILED
        assert tasks["stopped"].error == "handler_cancelled"
        assert (
            tasks["child"].status == TaskStatus.SKIPPED
            and tasks["other"].status == TaskStatus.SUCCEEDED
        )


async def test_cancel_running_tool_preserves_uncertain_effect_and_single_decision(tmp_path):
    entered = asyncio.Event()
    writes = []

    async def work(_):
        return AgentOutput(text="approved text")

    async def export(request):
        writes.append(request.text)
        entered.set()
        await asyncio.Event().wait()

    tool = TaskSpec(
        id="out", kind="tool", handler="export", description="export", dependencies=("make",)
    )
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        run = engine.submit(graph(node("make"), tool), RetryPolicy(), 2)
        await engine.runners[run.id]
        engine.decide(run.id, "out", "approved")
        await asyncio.wait_for(entered.wait(), 2)
        engine.cancel(run.id)
        assert store.tasks(run.id)["out"].error == "tool_outcome_unknown"
        with pytest.raises(ValueError):
            engine.decide(run.id, "out", "approved")
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        engine.recover()
        assert not engine.runners and writes == ["approved text"]
        assert store.run(run.id).status == RunStatus.CANCELLED


def test_event_write_fault_rolls_back_checkpoint_and_cancel_batch(tmp_path, caplog):
    import sqlite3

    store = Store(tmp_path)
    try:
        run = store.create(graph(node("a"), node("b")), RetryPolicy(), 2, "test")
        before = store.tasks(run.id)
        journal = store.events(run.id, 0)
        store.db.execute("""CREATE TEMP TRIGGER test_journal_fault BEFORE INSERT ON events
                         WHEN NEW.task_id='b' BEGIN SELECT RAISE(ABORT,'fixture'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            store.change(run.id, before["b"], TaskStatus.RUNNING, "attempt_started", attempts=1)
        caplog.set_level("INFO")
        caplog.clear()
        with pytest.raises(sqlite3.IntegrityError):
            store.end(run.id, RunStatus.CANCELLED, "test")
        assert not any("task_cancelled" in r.getMessage() for r in caplog.records)
        assert store.tasks(run.id) == before and store.events(run.id, 0) == journal
        assert store.run(run.id).status == RunStatus.QUEUED
        store.db.execute("DROP TRIGGER test_journal_fault")
        store.end(run.id, RunStatus.CANCELLED, "test")
        assert store.run(run.id).status == RunStatus.CANCELLED
    finally:
        store.close()


def test_engine_rejects_inert_global_configuration(tmp_path):
    store = Store(tmp_path)
    try:
        with pytest.raises(ValueError, match="global concurrency"):
            manager(store, lambda _: None, slots=0)
    finally:
        store.close()


async def test_checkpoint_write_failure_after_tool_effect_is_uncertain(tmp_path):
    writes = []

    async def work(_):
        return AgentOutput(text="payload")

    async def export(value):
        writes.append(value.text)
        return AgentOutput(text="saved")

    spec = TaskSpec(
        id="out", kind="tool", handler="export", description="save", dependencies=("make",)
    )
    async with running(tmp_path, work, tool=Export(export)) as (engine, store):
        run = engine.submit(graph(node("make"), spec), RetryPolicy(), 2)
        await engine.runners[run.id]
        store.db.execute("""CREATE TEMP TRIGGER fail_after_write BEFORE INSERT ON events
                            WHEN NEW.task_id='out' AND NEW.kind='attempt_succeeded'
                            BEGIN SELECT RAISE(ABORT,'journal failure'); END""")
        engine.decide(run.id, "out", "approved")
        await engine.runners[run.id]
        assert writes == ["payload"] and store.tasks(run.id)["out"].error == "tool_outcome_unknown"
        assert store.run(run.id).status == RunStatus.FAILED
        assert not any(
            e.task_id == "out" and e.kind == "attempt_succeeded" for e in store.events(run.id, 0)
        )
    async with running(tmp_path, work, tool=Export(export)) as (engine, _):
        engine.recover()
        assert not engine.runners and writes == ["payload"]
