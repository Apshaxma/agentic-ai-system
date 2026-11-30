# Agentic AI System

A local orchestration engine for running, inspecting, and replaying multi-agent workflows. The engine implements its own DAG validation, scheduling, checkpointing, and event replay in Python. Its agent and tool interfaces use no LangChain, CrewAI, or AutoGen.

The browser shows exactly which tasks ran, which dependencies held up progress, which attempts retried, and what an operator approved. Mock mode runs all three examples offline.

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

The default mock echoes fixture evidence and supplies a deterministic offline response when evidence is absent. It makes no network requests.

For Ollama, start the service and pull a local model. Then start the application with the native adapter:

```bash
ollama pull qwen2.5:0.5b
ENGINE_PROVIDER=ollama ENGINE_MODEL=qwen2.5:0.5b \
  uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

The native adapter defaults to `http://127.0.0.1:11434` when `ENGINE_ENDPOINT` is unset. A compatible hosted API uses `ENGINE_PROVIDER=compatible`, a Chat Completions base URL such as `https://api.openai.com/v1`, and `ENGINE_MODEL`. Set `ENGINE_API_KEY` through the environment or a gitignored `.env` when required. The compatible adapter expects a server that accepts `max_completion_tokens`. Hosted providers receive the user query and relevant source text and can incur charges.

Engine concurrency, timeout, attempt count, and retry delays are configurable. Copy [.env.example](.env.example) for the complete settings. The SQLite journal records run policy and per-run concurrency at submission. Use a separate data directory for different provider configurations when comparing models.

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

The image runs as UID 10001 with a single worker. The named volume preserves checkpoints and exports. Use a local filesystem and a dedicated data directory for each engine instance. Keep the service bound to loopback. The built-in API has one trusted local operator and no login or tenant isolation.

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

See the [evaluation](docs/EVALUATION.md), [baseline](docs/INITIAL_AUDIT.md) and [final audit](docs/FINAL_AUDIT.md) for measurements, provenance and limitations.

## Troubleshooting and limits

| Symptom | What to check |
|---|---|
| Retrieval retries then fails | Confirm the Ollama service is reachable from the app, the model is pulled, and the endpoint is its base URL. Data in completed siblings remains inspectable. |
| A run stays incomplete after changing providers | Restart with the original provider, endpoint and model to recover the run. You can also cancel it and use a new data directory for the new provider. |
| Another process owns the database | Run one Uvicorn worker and stop the other instance or choose a distinct `ENGINE_DATA_DIR`. |
| Export is waiting | Click the export node, inspect the data, and approve or deny. A parked run counts toward the live-run limit. |
| Proxy delays events | Keep SSE unbuffered and allow idle connections longer than the ten-second heartbeat. |
| An artifact's outcome is uncertain | Check the local artifacts directory before requesting another export. A sensitive attempt interrupted after beginning is never repeated automatically. |

Reports summarize supplied text or a model response. The application includes no web search, automated fact checking, PDF ingestion, or distributed workers. Structural validation checks headings and explicitly leaves factual verification to the operator. SQLite and exports retain plaintext source data. See [SECURITY.md](SECURITY.md) before using real documents.

[Learning guide](docs/LEARNING_GUIDE.md) · [Interview preparation](docs/INTERVIEW_PREPARATION.md) · [AI assistance](docs/AI_ASSISTANCE.md) · [Contribution guide](CONTRIBUTING.md) · [License status](LICENSE)
