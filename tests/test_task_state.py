"""
tests/test_task_state.py — Unit tests for the Task state machine.
"""

import pytest
from task import Task, TaskStatus, TaskType


@pytest.fixture
def task() -> Task:
    return Task(type=TaskType.RETRIEVE, description="test task")


class TestTaskStateMachine:

    def test_initial_state_is_pending(self, task):
        assert task.status == TaskStatus.PENDING

    def test_mark_running(self, task):
        task.mark_running()
        assert task.status == TaskStatus.RUNNING

    def test_mark_success(self, task):
        task.mark_running()
        task.mark_success("result data")
        assert task.status == TaskStatus.SUCCESS
        assert task.result == "result data"

    def test_mark_failed(self, task):
        task.mark_running()
        task.mark_failed("something went wrong")
        assert task.status == TaskStatus.FAILED
        assert task.error == "something went wrong"

    def test_mark_skipped(self, task):
        task.mark_skipped()
        assert task.status == TaskStatus.SKIPPED

    def test_is_ready_no_deps(self, task):
        assert task.is_ready(set()) is True

    def test_is_ready_with_satisfied_deps(self, task):
        dep_id = "abc123"
        task.dependencies = [dep_id]
        assert task.is_ready({dep_id}) is True

    def test_is_not_ready_with_unsatisfied_deps(self, task):
        task.dependencies = ["missing-id"]
        assert task.is_ready({"other-id"}) is False

    def test_retries_increment(self, task):
        assert task.retries == 0
        task.retries += 1
        assert task.retries == 1

    def test_result_is_none_initially(self, task):
        assert task.result is None

    def test_error_is_none_initially(self, task):
        assert task.error is None

    def test_unique_ids(self):
        t1 = Task(type=TaskType.RETRIEVE, description="a")
        t2 = Task(type=TaskType.RETRIEVE, description="b")
        assert t1.id != t2.id
