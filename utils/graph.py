"""Validation and deterministic topological ordering for bounded workflows."""

from collections import deque

from task import TaskSpec, Workflow


def topological_order(workflow: Workflow) -> tuple[TaskSpec, ...]:
    by_id = {spec.id: spec for spec in workflow.tasks}
    if len(by_id) != len(workflow.tasks):
        raise ValueError("Duplicate task ID")
    children: dict[str, list[str]] = {name: [] for name in by_id}
    remaining = {spec.id: len(spec.dependencies) for spec in workflow.tasks}
    for spec in workflow.tasks:
        for parent in spec.dependencies:
            if parent not in by_id:
                raise ValueError(f"Unknown dependency {parent} for {spec.id}")
            children[parent].append(spec.id)

    ready = deque(name for name, degree in remaining.items() if degree == 0)
    ordered = []
    while ready:
        name = ready.popleft()
        ordered.append(by_id[name])
        for child in children[name]:
            remaining[child] -= 1
            if remaining[child] == 0:
                ready.append(child)
    if len(ordered) != len(workflow.tasks):
        blocked = ", ".join(name for name, degree in remaining.items() if degree)
        raise ValueError(f"Dependency cycle blocks: {blocked}")
    return tuple(ordered)
