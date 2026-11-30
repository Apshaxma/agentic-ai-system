import pytest
from pydantic import ValidationError

from planner import EXAMPLES, Planner
from task import RetryPolicy, TaskSpec, Workflow
from utils.graph import topological_order


def node(name: str, *parents: str) -> TaskSpec:
    return TaskSpec(id=name, handler="worker", description=name, dependencies=parents)


def graph(*nodes: TaskSpec) -> Workflow:
    return Workflow(name="test", query="Question", tasks=nodes)


def test_stable_topological_order_of_diamond_and_independent_root():
    workflow = graph(
        node("join", "a", "b"), node("b", "root"), node("other"), node("root"), node("a", "root")
    )
    assert [task.id for task in topological_order(workflow)] == ["other", "root", "b", "a", "join"]


@pytest.mark.parametrize(
    ("workflow", "error"),
    [
        (graph(node("a", "a")), "cycle"),
        (graph(node("a", "b"), node("b", "a"), node("also")), "cycle"),
        (graph(node("a", "missing")), "Unknown dependency"),
        (graph(node("a"), node("a")), "Duplicate task ID"),
    ],
)
def test_rejects_invalid_graphs(workflow, error):
    with pytest.raises(ValueError, match=error):
        topological_order(workflow)


def test_schema_rejects_duplicate_dependencies_and_unbounded_configuration():
    with pytest.raises(ValidationError, match="Duplicate dependency"):
        node("a", "parent", "parent")
    with pytest.raises(ValidationError):
        node("../invalid")
    with pytest.raises(ValidationError):
        RetryPolicy(timeout=float("inf"))


@pytest.mark.parametrize("name", ["research", "document", "report"])
def test_offline_examples_have_expected_structure(name):
    workflow = Planner().plan("", name, example=True)
    assert workflow.query == EXAMPLES[name].query
    ordered = topological_order(workflow)
    roots = [task for task in ordered if not task.dependencies]
    assert tuple(task.source for task in roots) == EXAMPLES[name].sources
    assert ordered[-1].id == ("export" if name == "report" else "validate")


def test_document_source_and_research_without_source():
    with pytest.raises(ValueError, match="Supply document"):
        Planner().plan("Explain", "document")
    workflow = Planner().plan("Explain", "document", "Here is the incident log.")
    assert workflow.tasks[0].source == "Here is the incident log."
    assert Planner().plan("Explain").tasks[0].source is None


def test_bounded_multi_source_api_matches_example_entrypoint():
    planner = Planner()
    example = EXAMPLES["report"]
    assert planner.plan("", "report", example=True) == planner.plan_sources(
        example.query, "report", example.sources
    )
    with pytest.raises(ValueError, match="fifteen"):
        planner.plan_sources("question", "research", ("line",) * 16)
