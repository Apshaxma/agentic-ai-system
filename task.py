"""Validated workflow definitions and persisted execution state."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class TaskStatus(StrEnum):
    PENDING = "pending"
    WAITING_APPROVAL = "waiting_approval"
    RUNNING = "running"
    RETRY_WAIT = "retry_wait"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"

    @property
    def terminal(self) -> bool:
        return self in {self.SUCCEEDED, self.FAILED, self.SKIPPED, self.CANCELLED}


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def terminal(self) -> bool:
        return self in {self.SUCCEEDED, self.FAILED, self.CANCELLED}


class RetryPolicy(Schema):
    attempts: int = Field(default=3, ge=1, le=8)
    timeout: float = Field(default=30, gt=0, le=300)
    base_delay: float = Field(default=0.25, ge=0, le=60)
    max_delay: float = Field(default=5, ge=0, le=120)

    def delay(self, attempt: int) -> float:
        return min(self.max_delay, math.ldexp(self.base_delay, attempt - 1))


class TaskSpec(Schema):
    id: Identifier
    handler: Identifier
    kind: Literal["agent", "tool"] = "agent"
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)
    ]
    dependencies: tuple[Identifier, ...] = Field(default=(), max_length=16)
    source: Text | None = None
    policy: RetryPolicy | None = None

    @model_validator(mode="after")
    def check_dependencies(self) -> Self:
        if len(set(self.dependencies)) != len(self.dependencies):
            raise ValueError("Duplicate dependency")
        return self


class Workflow(Schema):
    name: Identifier
    query: Text
    tasks: tuple[TaskSpec, ...] = Field(min_length=1, max_length=48)


class Usage(Schema):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class EvidenceRecord(Schema):
    source: Identifier
    line: int = Field(ge=1, le=12_000)
    quote: Annotated[str, StringConstraints(min_length=1, max_length=1000)]

    @property
    def citation(self) -> str:
        return f"{self.source}:{self.line}"


class Claim(Schema):
    citation: str = Field(max_length=55)
    kind: Literal["fact", "recommendation"]


class EvidenceReview(Schema):
    records: tuple[EvidenceRecord, ...] = Field(default=(), max_length=512)
    claims: tuple[Claim, ...] = Field(default=(), max_length=512)
    context: int = Field(default=0, ge=0)
    uncertain: int = Field(default=0, ge=0)
    omitted: int = Field(default=0, ge=0)
    calls: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def verify_accounting(self) -> Self:
        ids = {record.citation for record in self.records}
        claims = {claim.citation for claim in self.claims}
        if len(ids) != len(self.records) or len(claims) != len(self.claims) or not claims <= ids:
            raise ValueError("Duplicate or unknown citation")
        if len(claims) + self.context + self.uncertain != len(ids):
            raise ValueError("Every record requires a disposition")
        return self


class AgentOutput(Schema):
    text: Text
    usage: Usage = Field(default_factory=Usage)
    review: EvidenceReview | None = None


class AgentInput(Schema):
    task_id: Identifier
    query: Text
    instruction: str
    source: Text | None = None
    verify_selection: bool = False
    review_lines: tuple[int, ...] | None = Field(default=None, max_length=32)
    dependencies: dict[Identifier, AgentOutput] = Field(max_length=16)


class TaskRecord(Schema):
    id: Identifier
    status: TaskStatus = TaskStatus.PENDING
    attempts: int = Field(default=0, ge=0)
    output: AgentOutput | None = None
    error: str | None = None
    retry_at: float | None = None
    latency_ms: float | None = None
    approval: Literal["approved", "denied"] | None = None


TRANSITIONS = {
    TaskStatus.PENDING: {
        TaskStatus.WAITING_APPROVAL,
        TaskStatus.RUNNING,
        TaskStatus.SKIPPED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.WAITING_APPROVAL: {TaskStatus.PENDING, TaskStatus.FAILED, TaskStatus.CANCELLED},
    TaskStatus.RUNNING: {
        TaskStatus.SUCCEEDED,
        TaskStatus.RETRY_WAIT,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.RETRY_WAIT: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
}


class RunRecord(Schema):
    id: str
    workflow: Workflow
    status: RunStatus
    policy: RetryPolicy
    concurrency: int
    created_at: float
    runtime_key: str
