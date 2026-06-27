"""
tests/test_planner.py — Unit tests for the Planner (JSON parsing + task wiring).

These tests do NOT call the OpenAI API; they test the parsing and wiring logic
directly using the private helpers.
"""

import pytest
from planner import Planner
from task import TaskType, TaskStatus


class TestPlannerParsing:
    """Tests for Planner._parse_json."""

    def test_valid_json_list(self):
        raw = '[{"type":"RETRIEVE","description":"foo","dependencies":[]}]'
        result = Planner._parse_json(raw)
        assert isinstance(result, list)
        assert result[0]["description"] == "foo"

    def test_strips_markdown_fences(self):
        raw = "```json\n[{\"type\":\"RETRIEVE\",\"description\":\"bar\",\"dependencies\":[]}]\n```"
        result = Planner._parse_json(raw)
        assert result[0]["description"] == "bar"

    def test_raises_on_non_json(self):
        with pytest.raises(ValueError, match="Planner could not parse"):
            Planner._parse_json("This is not JSON at all.")

    def test_raises_on_non_list(self):
        with pytest.raises(ValueError, match="Expected a JSON list"):
            Planner._parse_json('{"key":"value"}')


class TestPlannerTaskBuilding:
    """Tests for Planner._build_tasks."""

    def test_creates_correct_number_of_tasks(self):
        specs = [
            {"type": "RETRIEVE", "description": "A", "dependencies": []},
            {"type": "ANALYZE",  "description": "B", "dependencies": [0]},
        ]
        tasks = Planner._build_tasks(specs)
        assert len(tasks) == 2

    def test_dependency_indices_resolved_to_uuids(self):
        specs = [
            {"type": "RETRIEVE", "description": "A", "dependencies": []},
            {"type": "RETRIEVE", "description": "B", "dependencies": []},
            {"type": "ANALYZE",  "description": "C", "dependencies": [0, 1]},
        ]
        tasks = Planner._build_tasks(specs)
        assert tasks[2].dependencies == [tasks[0].id, tasks[1].id]

    def test_unknown_type_defaults_to_retrieve(self):
        specs = [{"type": "BOGUS", "description": "X", "dependencies": []}]
        tasks = Planner._build_tasks(specs)
        assert tasks[0].type == TaskType.RETRIEVE

    def test_all_tasks_start_pending(self):
        specs = [
            {"type": "RETRIEVE", "description": "A", "dependencies": []},
            {"type": "WRITE",    "description": "B", "dependencies": [0]},
        ]
        tasks = Planner._build_tasks(specs)
        for t in tasks:
            assert t.status == TaskStatus.PENDING

    def test_out_of_range_dependencies_ignored(self):
        specs = [{"type": "RETRIEVE", "description": "A", "dependencies": [99]}]
        tasks = Planner._build_tasks(specs)
        # Index 99 is out of range; should be silently dropped.
        assert tasks[0].dependencies == []
