"""Run a paired scheduler benchmark or evaluate the three example workflows."""

import argparse
import asyncio
import json
import platform
import sqlite3
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

import httpx

from agents import registries
from agents.providers import HTTPProvider, MockProvider, runtime_key
from config import Settings
from orchestrator import Orchestrator
from planner import Planner
from task import RunStatus, TaskSpec, Workflow
from utils.state import Store

ROOT = Path(__file__).resolve().parents[1]


async def execute(store, settings, provider, workflow, width, *, approve=False):
    agents, tools = registries(provider, settings.data_dir)
    engine = Orchestrator(
        store, agents, tools, concurrency=width, max_live_runs=1, runtime_key=runtime_key(settings)
    )
    try:
        run = engine.submit(workflow, settings.policy(), width)
        await engine.runners[run.id]
        if approve and store.run(run.id).status == RunStatus.WAITING_APPROVAL:
            engine.decide(run.id, "export", "approved")
            await engine.runners[run.id]
        return store.run(run.id), store.tasks(run.id), store.events(run.id, 0)
    finally:
        await engine.close()


def environment():
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "sqlite": sqlite3.sqlite_version,
    }


async def scheduler(samples, delay):
    workflow = Workflow(
        name="benchmark",
        query="Review independent synthetic notes",
        tasks=(
            *(
                TaskSpec(
                    id=f"source-{i}",
                    handler="retrieve",
                    description="Read source",
                    source=f"Benchmark source number {i}",
                )
                for i in range(16)
            ),
            TaskSpec(
                id="join",
                handler="analyze",
                description="Combine sources",
                dependencies=tuple(f"source-{i}" for i in range(16)),
            ),
        ),
    )
    measurements = {1: [], 4: []}
    with tempfile.TemporaryDirectory() as directory:
        settings = Settings(data_dir=Path(directory), _env_file=None)
        store = Store(settings.data_dir)
        try:
            for pair in range(samples + 1):
                for width in (1, 4) if pair % 2 == 0 else (4, 1):
                    tracemalloc.start()
                    started = time.perf_counter()
                    run, tasks, _ = await execute(
                        store, settings, MockProvider(delay), workflow, width
                    )
                    elapsed = (time.perf_counter() - started) * 1000
                    _, peak = tracemalloc.get_traced_memory()
                    tracemalloc.stop()
                    if run.status != RunStatus.SUCCEEDED or any(
                        node.attempts != 1 for node in tasks.values()
                    ):
                        raise RuntimeError(
                            "Benchmark workflow did not succeed on the first attempt"
                        )
                    if pair:
                        measurements[width].append(
                            {"wall_ms": round(elapsed, 3), "peak_heap_bytes": peak}
                        )
        finally:
            store.close()
    medians = {
        width: {
            "wall_ms": statistics.median(item["wall_ms"] for item in values),
            "peak_heap_bytes": statistics.median(item["peak_heap_bytes"] for item in values),
        }
        for width, values in measurements.items()
    }
    return {
        "environment": environment(),
        "warmup_pairs": 1,
        "measured_pairs": samples,
        "dag": "16 independent source nodes followed by one fan-in",
        "mock_io_delay_ms": delay * 1000,
        "median": medians,
        "samples": measurements,
        "median_speedup": round(medians[1]["wall_ms"] / medians[4]["wall_ms"], 3),
    }


async def evaluate(provider_name, endpoint, model):
    expected = json.loads((ROOT / "examples" / "evaluation.json").read_text())
    results = {}
    with tempfile.TemporaryDirectory() as directory:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(180, connect=4),
            trust_env=False,
        ) as client:
            settings = Settings(
                provider=provider_name,
                endpoint=endpoint,
                model=model,
                task_timeout=180,
                max_attempts=1,
                data_dir=Path(directory),
                _env_file=None,
            )
            provider = MockProvider() if provider_name == "mock" else HTTPProvider(settings, client)
            store = Store(settings.data_dir)
            try:
                for name, groups in expected.items():
                    workflow = Planner().plan("", name, example=True)
                    started = time.perf_counter()
                    run, tasks, _ = await execute(
                        store, settings, provider, workflow, 1, approve=True
                    )
                    report = tasks["write"].output
                    text = report.text if report else ""
                    validation = tasks["validate"].output
                    sections = ["## Question", "## Findings", "## Limits"]
                    checks = {
                        group[0]: any(term in text.casefold() for term in group) for group in groups
                    }
                    results[name] = {
                        "status": run.status,
                        "wall_ms": round((time.perf_counter() - started) * 1000, 3),
                        "anchor_checks": checks,
                        "structural_checks": {
                            section: section in text.splitlines() for section in sections
                        },
                        "validator_output": validation.text if validation else None,
                        "report": text,
                        "nodes": {
                            name: {
                                "status": task.status,
                                "error": task.error,
                                "latency_ms": task.latency_ms,
                                "usage": task.output.usage.model_dump() if task.output else None,
                            }
                            for name, task in tasks.items()
                        },
                    }
            finally:
                store.close()
    return {
        "environment": environment(),
        "provider": provider_name,
        "model": model or None,
        "anchors_passed": sum(sum(item["anchor_checks"].values()) for item in results.values()),
        "anchors_total": sum(map(len, expected.values())),
        "workflows": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    perf = actions.add_parser("scheduler")
    perf.add_argument("--samples", type=int, default=9)
    perf.add_argument("--mock-delay", type=float, default=0.04)
    quality = actions.add_parser("quality")
    quality.add_argument("--provider", choices=["mock", "ollama"], default="mock")
    quality.add_argument("--endpoint", default="")
    quality.add_argument("--model", default="")
    args = parser.parse_args()
    if args.command == "scheduler":
        if args.samples < 1 or args.mock_delay < 0:
            parser.error("Samples must be positive and mock delay must be nonnegative")
        result = asyncio.run(scheduler(args.samples, args.mock_delay))
    else:
        result = asyncio.run(evaluate(args.provider, args.endpoint, args.model))
    print(json.dumps(result, indent=2))
    if args.command == "quality" and any(
        case["status"] != RunStatus.SUCCEEDED for case in result["workflows"].values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
