"""Finite Linux soak of the single-owner scheduler with disk checkpoints."""

import asyncio
import gc
import json
import os
import tempfile
import time
import tracemalloc
from contextlib import closing
from pathlib import Path

from agents.base import Registry
from benchmarks.run import environment
from orchestrator import CapacityError, Orchestrator
from task import AgentOutput, RetryPolicy, TaskSpec, Workflow
from utils.state import Store


class Worker:
    def __init__(self):
        self.active = self.peak = self.calls = 0

    async def run(self, request):
        self.active += 1
        self.peak = max(self.peak, self.active)
        self.calls += 1
        try:
            await asyncio.sleep(0.005)
            return AgentOutput(text=request.task_id)
        finally:
            self.active -= 1


def resources(directory):
    rss = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return dict(
        rss_bytes=rss,
        fd_count=len(os.listdir("/proc/self/fd")),
        traced_bytes=tracemalloc.get_traced_memory()[0],
        sqlite_bytes=sum(p.stat().st_size for p in directory.glob("engine.sqlite3*")),
    )


async def run():
    roots = tuple(TaskSpec(id=f"r{i}", handler="worker", description="read") for i in range(4))
    workflow = Workflow(
        name="load",
        query="read",
        tasks=(
            *roots,
            TaskSpec(
                id="join",
                handler="worker",
                description="join",
                dependencies=tuple(r.id for r in roots),
            ),
        ),
    )
    worker = Worker()
    agents = Registry()
    agents.register("worker", worker)
    samples = []
    with tempfile.TemporaryDirectory() as name, closing(Store(Path(name))) as store:
        engine = Orchestrator(
            store, agents, Registry(), concurrency=4, max_live_runs=16, runtime_key="load"
        )
        tracemalloc.start()
        try:
            baseline = resources(Path(name))
            for _ in range(6):
                started = time.monotonic()
                ids = [engine.submit(workflow, RetryPolicy(attempts=1), 3).id for _ in range(16)]
                try:
                    engine.submit(workflow, RetryPolicy(), 1)
                except CapacityError:
                    pass
                else:
                    raise RuntimeError("live-run cap exceeded")
                async with asyncio.timeout(60):
                    await asyncio.gather(*(engine.runners[i] for i in ids))
                await asyncio.sleep(0)
                if engine.runners or engine.wakes or worker.active or worker.peak > 4:
                    raise RuntimeError("runner or slot lifecycle mismatch")
                for i in ids:
                    records = store.tasks(i)
                    if (
                        store.run(i).status != "succeeded"
                        or len(records) != 5
                        or any(t.attempts != 1 for t in records.values())
                    ):
                        raise RuntimeError("unfinished or duplicated work")
                gc.collect()
                samples.append(
                    dict(
                        wall_ms=round(1000 * (time.monotonic() - started), 2),
                        **resources(Path(name)),
                    )
                )
        finally:
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            await engine.close()
        integrity = store.db.execute("PRAGMA integrity_check").fetchone()[0]
    return dict(
        environment=environment(),
        runs=96,
        tasks=worker.calls,
        peak_active=worker.peak,
        rejected_at_capacity=6,
        baseline=baseline,
        waves=samples,
        peak_traced_bytes=peak,
        integrity_check=integrity,
    )


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
