# Technical highlights

| Design question | Decision and evidence |
|---|---|
| Who controls execution? | Python templates and a registry define the graph and capabilities. Source text enters provider calls as data. [Planner](../planner.py) |
| How is parallelism bounded? | Readiness scans follow validated dependency order. Per-run and global limits bound active work, and retry backoff releases its slot. [Scheduler](../orchestrator.py) |
| How does the UI resume? | Committed journal events have cursors. Each SSE reader independently replays rows after its cursor. [Streamer](../streamer.py) |
| What limits unattended use? | Quote and citation validation can succeed despite omissions and misclassified context. The single operator reviews the report before a sensitive export. [Evaluation](EVALUATION_REPORT.md) |

## Resume bullets

- Verified a Python asyncio DAG scheduler across 96 concurrent-workload runs and 480 task executions, with global and per-run concurrency limits.
- Validated SQLite checkpoint recovery, SSE replay and approval-gated exports with 63 tests on each of three Python versions plus two browser/process tests.
- Evaluated local Ollama report quality against labeled evidence, identifying 2/10 complete held-out answers despite 10/10 successful workflow executions.

These bullets describe engineering verification. Credit AI assistance and identify the work you personally reviewed when presenting the project. [Disclosure](AI_ASSISTANCE.md)
