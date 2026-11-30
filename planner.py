"""Trusted workflow templates for research, document analysis and reporting."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from task import Schema, TaskSpec, Text, Workflow

WorkflowName = Literal["research", "document", "report"]


class Example(Schema):
    query: Text
    sources: tuple[Text, ...]


EXAMPLES = TypeAdapter(dict[str, Example]).validate_json(
    (Path(__file__).resolve().parent / "examples" / "sources.json").read_bytes()
)


class Planner:
    def plan(
        self,
        query: str,
        workflow: WorkflowName = "research",
        document: str | None = None,
        *,
        example: bool = False,
    ) -> Workflow:
        sources: tuple[str | None, ...]
        if example:
            query = EXAMPLES[workflow].query
            sources = EXAMPLES[workflow].sources
        elif document is not None:
            sources = (document,)
        elif workflow == "document":
            raise ValueError("Supply document text or load the example")
        else:
            sources = (None,)

        tasks = [
            TaskSpec(
                id=f"source-{index}",
                handler="retrieve",
                description=f"Review source {index}",
                source=source,
            )
            for index, source in enumerate(sources, start=1)
        ]
        tasks.extend(
            (
                TaskSpec(
                    id="analyze",
                    handler="analyze",
                    description="Compare evidence and extract findings",
                    dependencies=tuple(task.id for task in tasks),
                ),
                TaskSpec(
                    id="write",
                    handler="write",
                    description="Write report",
                    dependencies=("analyze",),
                ),
                TaskSpec(
                    id="validate",
                    handler="validate",
                    description="Check report structure",
                    dependencies=("write",),
                ),
            )
        )
        if workflow == "report":
            tasks.append(
                TaskSpec(
                    id="export",
                    handler="export_report",
                    kind="tool",
                    description="Save report locally",
                    dependencies=("write", "validate"),
                )
            )
        return Workflow(name=workflow, query=query, tasks=tuple(tasks))
