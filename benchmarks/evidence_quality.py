"""Evaluate published report text against a separately authored source-line answer key."""

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import tempfile
import time
from contextlib import closing
from pathlib import Path

import httpx

from agents.providers import HTTPProvider, MockProvider
from benchmarks.run import ROOT, environment, execute
from config import Settings
from planner import Planner
from utils.state import Store

SECTIONS = {"## Findings": "fact", "## Source recommendations": "recommendation"}
EMPTY = {"fact": "No supported factual finding.", "recommendation": "No supported recommendation."}


def grade(text, sources, gold, other_roles=None):
    source_roles = {**(other_roles or {}), **gold}
    catalog = {
        f"source-{i}:{j}": line.strip()
        for i, source in enumerate(sources, 1)
        for j, line in enumerate(source.splitlines(), 1)
        if line.strip()
    }
    role = None
    emitted = []
    hits = set()
    for line in text.splitlines():
        if line.startswith("## "):
            role = SECTIONS.get(line)
        elif role and line and line != EMPTY[role]:
            match = re.fullmatch(r"- \[([a-z0-9-]+:[0-9]+)\] (.+)", line)
            citation, quote = match.groups() if match else (None, line)
            exact = citation in catalog and catalog[citation] == quote
            # Exact source text can still be irrelevant or mislabelled.
            role_correct = exact and gold.get(citation) == role
            if role_correct:
                hits.add(citation)
            emitted.append(
                {
                    "id": citation,
                    "kind": role,
                    "quote": quote,
                    "exact": exact,
                    "supported": exact and source_roles.get(citation) == role,
                    "gold_match": role_correct,
                }
            )
    return emitted, hits


def tokens(nodes, field):
    counts = [getattr(node.usage, field) if node else None for node in nodes]
    return None if None in counts else sum(counts)


async def evaluate(split, provider_name, endpoint, model):
    path = ROOT / "benchmarks" / "cases" / f"{split}.json"
    cases = json.loads(path.read_bytes())
    results = []
    with tempfile.TemporaryDirectory() as directory, closing(Store(Path(directory))) as store:
        settings = Settings(
            provider=provider_name,
            model=model,
            endpoint=endpoint,
            max_attempts=1,
            task_timeout=120,
            data_dir=Path(directory),
            _env_file=None,
        )
        async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
            provider = MockProvider() if provider_name == "mock" else HTTPProvider(settings, client)
            for case in cases:
                start = time.perf_counter()
                workflow = Planner().plan_sources(
                    case["query"], case["template"], tuple(case["sources"]) or (None,)
                )
                run, tasks, _ = await execute(store, settings, provider, workflow, 1, approve=True)
                elapsed = round(1000 * (time.perf_counter() - start), 2)
                output = tasks["write"].output
                body = output.text if output else ""
                emitted, hits = grade(body, case["sources"], case["gold"], case.get("other_roles"))
                abstention = all(s in body.splitlines() for s in EMPTY.values())
                correct = (
                    run.status == "succeeded"
                    and len(hits) == len(case["gold"])
                    and all(row["gold_match"] for row in emitted)
                    and (bool(case["gold"]) or abstention)
                )
                src = [node.output for name, node in tasks.items() if name.startswith("source-")]
                results.append(
                    dict(
                        id=case["id"],
                        status=run.status,
                        completed=correct,
                        expected=len(case["gold"]),
                        covered=len(hits),
                        claims=emitted,
                        report=body,
                        latency_ms=elapsed,
                        input_tokens=tokens(src, "input_tokens"),
                        output_tokens=tokens(src, "output_tokens"),
                        calls=sum(n.review.calls for n in src if n and n.review),
                    )
                )
    claims = [row for r in results for row in r["claims"]]
    exact = sum(row["exact"] for row in claims)
    facts = [row for row in claims if row["kind"] == "fact"]
    matched = sum(row["gold_match"] for row in claims)

    def total(field):
        values = [r[field] for r in results]
        return None if None in values else sum(values)

    return dict(
        environment=environment(),
        split=split,
        dataset_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        provider=provider_name,
        model=model or None,
        cases=results,
        totals=dict(
            cases=len(results),
            workflow_success=sum(r["status"] == "succeeded" for r in results),
            task_complete=total("completed"),
            claims=len(claims),
            citation_supported=exact,
            relevant_and_correctly_typed=matched,
            factual_claims=len(facts),
            supported_facts=sum(r["supported"] for r in facts),
            unsupported=sum(not r["supported"] for r in claims),
            unsupported_recommendations=sum(
                not r["supported"] and r["kind"] == "recommendation" for r in claims
            ),
            expected=total("expected"),
            covered=total("covered"),
            median_latency_ms=statistics.median(r["latency_ms"] for r in results),
            calls=total("calls"),
            input_tokens=total("input_tokens"),
            output_tokens=total("output_tokens"),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True, choices=["development", "challenge", "heldout"])
    parser.add_argument("--provider", choices=["mock", "ollama"], default="mock")
    parser.add_argument("--endpoint", default="")
    parser.add_argument("--model", default="")
    args = parser.parse_args()
    print(
        json.dumps(
            asyncio.run(evaluate(args.split, args.provider, args.endpoint, args.model)),
            indent=2,
            ensure_ascii=False,
        )
    )
