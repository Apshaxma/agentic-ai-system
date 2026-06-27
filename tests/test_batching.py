"""
tests/test_batching.py — Unit tests for the manual batching utility.
"""

import pytest
from task import Task, TaskType
from utils.batching import build_batches


def make_task(task_type: TaskType = TaskType.RETRIEVE, deps: list[str] = None) -> Task:
    return Task(type=task_type, description="test task", dependencies=deps or [])


class TestBuildBatches:

    def test_single_task_gives_one_batch(self):
        t = make_task()
        batches = build_batches([t])
        assert len(batches) == 1
        assert batches[0] == [t]

    def test_independent_tasks_in_same_batch(self):
        t1 = make_task()
        t2 = make_task()
        batches = build_batches([t1, t2], batch_size=10)
        assert len(batches) == 1
        batch_ids = {t.id for t in batches[0]}
        assert batch_ids == {t1.id, t2.id}

    def test_dependent_tasks_in_separate_batches(self):
        t1 = make_task()
        t2 = make_task(deps=[t1.id])
        batches = build_batches([t1, t2])
        # t1 must be in an earlier batch than t2
        flat = [t for batch in batches for t in batch]
        assert flat.index(t1) < flat.index(t2)

    def test_chain_of_three_creates_three_batches(self):
        t1 = make_task()
        t2 = make_task(deps=[t1.id])
        t3 = make_task(deps=[t2.id])
        batches = build_batches([t1, t2, t3], batch_size=10)
        assert len(batches) == 3

    def test_batch_size_limits_concurrency(self):
        tasks = [make_task() for _ in range(7)]  # all independent
        batches = build_batches(tasks, batch_size=3)
        # 7 tasks in batches of 3 → ceil(7/3) = 3 batches
        assert len(batches) == 3
        # First two batches should have 3 tasks; last should have 1
        sizes = [len(b) for b in batches]
        assert sizes == [3, 3, 1]

    def test_diamond_dependency_correct_order(self):
        """
        t1
        ├─ t2 (depends on t1)
        └─ t3 (depends on t1)
             └─ t4 (depends on t2, t3)
        """
        t1 = make_task()
        t2 = make_task(deps=[t1.id])
        t3 = make_task(deps=[t1.id])
        t4 = make_task(deps=[t2.id, t3.id])

        batches = build_batches([t1, t2, t3, t4], batch_size=10)
        flat = [t for batch in batches for t in batch]
        assert flat.index(t1) < flat.index(t2)
        assert flat.index(t1) < flat.index(t3)
        assert flat.index(t2) < flat.index(t4)
        assert flat.index(t3) < flat.index(t4)
