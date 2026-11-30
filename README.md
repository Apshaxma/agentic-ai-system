# Agentic AI System

A local orchestration engine for running, inspecting, and replaying multi-agent workflows. The engine implements its own DAG validation, scheduling, checkpointing, and event replay in Python. Its agent and tool interfaces use no LangChain, CrewAI, or AutoGen.

The browser shows exactly which tasks ran, which dependencies held up progress, which attempts retried, and what an operator approved. Mock mode runs all three examples offline.

## What this project solves

When two source reviews, a report writer and a file export share a workflow, a terminal message cannot tell an operator which work survived a crash or what was approved. This supervised, single-operator engineering prototype makes those decisions inspectable. Its engineering objectives are bounded parallelism, durable history and explicit authorization before a local side effect.

```mermaid
flowchart LR
    Browser["Dashboard and history player"] <-->|"JSON and SSE"| API["FastAPI transport"]
    API --> Planner["Trusted workflow templates"]
    Planner --> Engine["AsyncIO DAG engine"]
    API --> Engine
    Engine --> Store[("SQLite checkpoints and event journal")]
    API --> Store
    Engine --> Agents["Agent registry"]
    Agents --> Providers["Mock / Ollama / compatible provider"]
    Engine --> Approval["Persistent approval gate"]
    Approval --> Tools["Tool registry"]
    Tools --> Artifact["Local text export"]
```

The trusted planner decomposes each example into a directed acyclic graph (DAG). The asyncio scheduler starts a node when its parents succeed and both run-level and global capacity permit. Two source reviews can overlap before the analyzer joins them. Each state transition and its event commit together in SQLite. After a restart, completed work remains available, interrupted ordinary attempts follow their retry budget, and an interrupted export with an uncertain outcome needs operator inspection. The dashboard streams committed events over Server-Sent Events (SSE) and can replay them from a saved cursor. [Architecture and recovery rules](docs/architecture.md)

## Measured outcomes

| Question | Result on the reviewed candidate |
|---|---|
| Does concurrency help simulated I/O? | 16 independent 40 ms waits and a join, one warm-up pair and nine measured pairs. Median elapsed time fell from 791.812 ms at width one to 231.648 ms at width four (3.42×). [Samples](docs/evidence/independent/revised-scheduler.json) |
| How was execution checked? | 63 tests passed on each of Python 3.12, 3.13 and 3.14, plus two browser/process tests. Python 3.12 combined statement and branch coverage was 97.69%. [Release checklist](docs/RELEASE_CHECKLIST.md) |
| What does the deterministic demo show? | Offline mock mode recovered 15/15 original anchors with zero model tokens. On the audit's ten held-out cases it produced 7/10 complete answers. [Evaluation](docs/EVALUATION_REPORT.md) |
| What did a real local model achieve? | Native Ollama Qwen2.5 0.5B recovered 14/15 original anchors. All ten audit holdouts ran to completion, but only 2/10 answers were complete. Evidence coverage was 9/13, unsupported claims 2/13 and median latency 4.38 s. A later 30-case comparison scored the same implementation at 7/30 complete. [Audit results](docs/EVALUATION_REPORT.md) · [Later comparison](docs/EXPERIMENTAL_LEARNINGS.md) |

Use synthetic or operator-approved source text, inspect omissions and verify recommendations before approving an export. One local operator owns the database. There is no user login, hosted-provider quality measurement or multi-tenant isolation. See the [known limitations](docs/KNOWN_LIMITATIONS.md).

**Portfolio walkthrough.** Start with the [five-minute demo](docs/DEMO_GUIDE.md), then read the [project case study](docs/PROJECT_CASE_STUDY.md) and [technical highlights](docs/TECHNICAL_HIGHLIGHTS.md). OpenAI Codex assisted with implementation, tests and documentation. The repository records its contributions and the owner's role in reviewing the work. [AI assistance disclosure](docs/AI_ASSISTANCE.md)

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```bash
uv sync --locked --python 3.12
uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

Open [the local dashboard](http://127.0.0.1:8000). Select a workflow and choose **Run example**.

| Demo | What to inspect |
|---|---|
| Research | Two independent evidence reviews converge into a comparison of campus solar and offshore wind. |
| Document analysis | A synthetic incident note becomes a report with operational details and follow-ups. Paste your own plain text to run a custom review. |
| Report generation | A reliability update combines two sources. Inspect the exact report at the export node, then approve or deny saving it. |

Click any task to inspect its outcome and latency. Provider token counts appear when reported by the provider. Select any history entry and use **Play**, the slider, or individual trace rows to replay execution. **Latest** returns to the current state. Run history survives a restart. Local exports are written to `.engine/artifacts/` by default.

## Provider settings

The default mock labels supplied lines deterministically. Empty input produces an explicit abstention with zero provider calls. The mock makes no network requests.

For Ollama, start the service and pull a local model. Then start the application with the native adapter:

```bash
ollama pull qwen2.5:0.5b
ENGINE_PROVIDER=ollama ENGINE_MODEL=qwen2.5:0.5b \
  uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

Report generation selects exact source lines and cites their source ID and line number. The provider can classify those lines and gets one bounded recheck of omitted or uncertain lines per attempt. Review the original text before acting on a recommendation.

The native adapter defaults to `http://127.0.0.1:11434` when `ENGINE_ENDPOINT` is unset. A compatible hosted API uses `ENGINE_PROVIDER=compatible`, a Chat Completions base URL such as `https://api.openai.com/v1`, and `ENGINE_MODEL`. Set `ENGINE_API_KEY` through the environment or a gitignored `.env` when required. The compatible adapter expects a server that accepts `max_completion_tokens`. Hosted providers receive the user query and relevant source text and can incur charges.

Engine concurrency, live SSE readers, timeouts, attempt count and retry delays are configurable. Copy [.env.example](.env.example) for the complete settings. The SQLite journal records run policy and per-run concurrency at submission. Use a separate data directory for different provider configurations when comparing models.

## HTTP API

```bash
curl -sS http://127.0.0.1:8000/api/runs -H 'Content-Type: application/json' \
  -d '{"workflow":"research","example":true}'
curl -N http://127.0.0.1:8000/api/runs/<run-id>/events
```

Replace `<run-id>` with the returned UUID. Paste source text in the optional `document` field with a `query` for custom runs. The API is documented at [local OpenAPI docs](http://127.0.0.1:8000/docs).

| Endpoint | Purpose |
|---|---|
| `POST /api/runs` | Start a trusted workflow and return its UUID. |
| `GET /api/runs` | List the most recent runs. |
| `GET /api/runs/{id}` | Inspect workflow, task checkpoints, and actions. |
| `GET /api/runs/{id}/events` | Follow or replay SSE. Use `Last-Event-ID` or `?after=` to resume. |
| `POST /api/runs/{id}/tasks/{task}/approval` | Resolve a waiting tool with `{"decision":"approved"}` or `{"decision":"denied"}`. |
| `POST /api/runs/{id}/cancel` | Cancel remaining work. Send JSON `{}`. |
| `POST /run` and `GET /result?run_id={id}` | Start with a streaming response and get a specific report. The stream includes `X-Run-ID`. |

The direct engine API accepts custom graphs through `Orchestrator.submit(Workflow(...), policy, concurrency)`. The HTTP API exposes the three reviewed templates. See the [architecture walkthrough](docs/architecture.md) for extension points and failure semantics.

## Run a local container

```bash
docker build --tag agentic-ai-system:v2 .
docker volume create agentic-ai-data
docker run --rm --name agentic-ai-system -p 127.0.0.1:8000:8000 \
  -v agentic-ai-data:/data agentic-ai-system:v2
```

The image builds with Docker BuildKit and runs as UID 10001 with a single worker. The named volume preserves checkpoints and exports. Use a local filesystem and a dedicated data directory for each engine instance. Keep the service bound to loopback. The built-in API has one trusted local operator and no login or tenant isolation.

## Verification

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest --cov --cov-branch --cov-fail-under=85
uv run --locked --group browser playwright install --only-shell chromium
uv run --locked --group browser pytest verification -q
uv run --locked python -m benchmarks.run scheduler
uv run --locked python -m benchmarks.run quality
```

Read the [independent audit](docs/INDEPENDENT_AUDIT.md), [current evaluation](docs/EVALUATION_REPORT.md) and [release decision](docs/RELEASE_READINESS.md). The earlier [baseline](docs/INITIAL_AUDIT.md) and [upgrade audit](docs/FINAL_AUDIT.md) record the historical claims.

For an upgrade, finish or cancel pending work first. Stop the service and copy the complete private data directory before changing versions. The new engine reads completed v2 runs and parks unfinished runs created with the earlier evidence contract. Restore the backup with the original revision for rollback.

## Troubleshooting and limits

| Symptom | What to check |
|---|---|
| Retrieval retries then fails | Confirm the Ollama service is reachable from the app, the model is pulled, and the endpoint is its base URL. Data in completed siblings remains inspectable. |
| A run stays incomplete after changing providers | For a pending run, restore the matching engine revision, provider, endpoint and model using a compatible data directory. You can also cancel it and use a new data directory for the new provider. |
| Another process owns the database | Run one Uvicorn worker and stop the other instance or choose a distinct `ENGINE_DATA_DIR`. |
| Export is waiting | Click the export node, inspect the data, and approve or deny. A parked run counts toward the live-run limit. |
| Proxy delays events | Keep SSE unbuffered and allow idle connections longer than the ten-second heartbeat. |
| An artifact's outcome is uncertain | Check the local artifacts directory before requesting another export. A sensitive attempt interrupted after beginning is never repeated automatically. |

Reports quote bounded source records. The validator checks the visible text, citations and omissions against retrieval checkpoints. The operator assesses relevance, source truth and whether a quoted action applies. SQLite and exports retain plaintext source data. See [SECURITY.md](SECURITY.md) before using real documents.

[Learning guide](docs/LEARNING_GUIDE.md) · [Interview preparation](docs/INTERVIEW_PREPARATION.md) · [AI assistance](docs/AI_ASSISTANCE.md) · [Contribution guide](CONTRIBUTING.md) · [License status](LICENSE)
