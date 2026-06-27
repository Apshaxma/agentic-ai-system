"""
task.py — Pydantic models for tasks and their state machine.

State transitions:
    PENDING → RUNNING → SUCCESS
                      → FAILED
    PENDING → SKIPPED  (when a dependency failed)
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    """Exhaustive set of states a task can occupy."""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED  = "FAILED"
    SKIPPED = "SKIPPED"


class TaskType(str, Enum):
    """Maps to a specific agent implementation."""
    RETRIEVE = "RETRIEVE"
    ANALYZE  = "ANALYZE"
    WRITE    = "WRITE"
    VALIDATE = "VALIDATE"


class Task(BaseModel):
    """
    A single unit of work in the agentic pipeline.

    Attributes:
        id:           Unique identifier (UUID4).
        type:         Which agent should execute this task.
        description:  Human-readable description passed to the agent as its prompt.
        dependencies: IDs of tasks that must reach SUCCESS before this one runs.
        status:       Current state-machine position.
        result:       Output produced by the agent (populated on SUCCESS).
        error:        Error message (populated on FAILED).
        retries:      Number of retry attempts consumed so far.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: TaskType
    description: str
    dependencies: list[str] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Any] = None
    error: Optional[str] = None
    retries: int = 0

    # ── State-machine helpers ─────────────────────────────────────────────────

    def mark_running(self) -> None:
        """Transition PENDING → RUNNING."""
        self.status = TaskStatus.RUNNING

    def mark_success(self, result: Any) -> None:
        """Transition RUNNING → SUCCESS and store the result."""
        self.status = TaskStatus.SUCCESS
        self.result = result

    def mark_failed(self, reason: str) -> None:
        """Transition RUNNING → FAILED and record the reason."""
        self.status = TaskStatus.FAILED
        self.error = reason

    def mark_skipped(self) -> None:
        """Transition PENDING → SKIPPED when a dependency has failed."""
        self.status = TaskStatus.SKIPPED

    def is_ready(self, completed_ids: set[str]) -> bool:
        """Return True when all dependencies are satisfied."""
        return all(dep in completed_ids for dep in self.dependencies)

    def __repr__(self) -> str:
        return f"Task(id={self.id[:8]}, type={self.type}, status={self.status})"
