# ![Agentic AI System — local workflow orchestration](docs/assets/banner.svg)

**A framework-independent Python asyncio engine that runs agent workflows as dependency graphs, checkpoints each transition and asks a human before saving a report.** Two source reviews can run concurrently, survive an interruption and converge on a report whose citations an operator can inspect. Built for supervised evaluation by one local operator.

[![Python tested on 3.12 through 3.14](https://img.shields.io/badge/Python-3.12–3.14-274973)](#verification) [![Local storage SQLite](https://img.shields.io/badge/storage-SQLite-165a70)](utils/state.py) [![Deployment scope single operator](https://img.shields.io/badge/scope-single_operator-215e65)](#security-and-limits)

[Quick start](#quick-start) · [Dashboard](#dashboard) · [Architecture](#architecture) · [HTTP API](docs/OPERATOR_REFERENCE.md) · [Benchmarks](#benchmarks) · [Model results](#model-results) · [Five-minute demo](docs/DEMO_GUIDE.md)

![Two live source-review tasks run side by side before the report can advance](docs/assets/dag-execution.png)

## Engineering highlights

| Measured outcome | What the measurement covers |
|---|---|
| **63 tests** on each of Python **3.12, 3.13 and 3.14** | The same suite on three interpreters, plus two separate browser/process tests. [Checks](docs/RELEASE_CHECKLIST.md) |
| **97.69% combined coverage** · **94.78% branch-only** | Python 3.12 exercised 964/980 statements and 218/230 branches in the configured source set. [Audit](docs/INDEPENDENT_AUDIT.md) |
| **3.42× synthetic I/O speedup** | Four attempt slots versus one, on a fixed graph of simulated waits. [Paired samples](docs/evidence/independent/revised-scheduler.json) |
| **96 runs · 480 tasks** | Six load waves, four roots and one join per run. No duplicate attempts observed in this workload. Six excess submissions were rejected. [Load record](docs/evidence/independent/load.json) |
| **13 events replayed after container recreation** | Same volume, identical checkpoint and journal, runtime UID 10001. [Docker smoke result](docs/evidence/independent/container.json) |
| **87/100 engineering assessment** | A separate project audit scored the implementation against the original rubric. This is a project assessment with published deductions, without external certification. [Scoring record](docs/INDEPENDENT_AUDIT.md) |

## Why build a scheduler?

In a sequential pipeline, a slow source delays an independent source. In an unbounded parallel pipeline, retries can crowd out healthy work. After a crash, blindly rerunning the workflow risks repeating an export. Here the planner defines a trusted graph, the scheduler admits ready tasks within capacity, and the journal records what actually happened. The browser can reconstruct a run and show exactly what an operator approved.

| Approach | Design choice and consequence |
|---|---|
| Sequential stages | Simple ordering. A DAG costs more to validate and inspect, but allows each child to start as soon as its own prerequisites succeed. |
| Agent framework or distributed queue | This implementation owns its scheduling and recovery rules directly. One asyncio process and SQLite keep it runnable locally. Multi-host coordination is outside its scope. |
| Live model for every demonstration | A deterministic provider exercises the same orchestration offline. Ollama lets an evaluator separately measure the quality and cost of actual classifications. |

## Quick start

From a checkout containing the reviewed engine, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```bash
uv sync --locked --python 3.12
uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

Open [the local dashboard](http://127.0.0.1:8000), select **Report generation**, and click **Run example**. Inspect the preview, choose **Approve export**, then click **Write report** to see the cited findings. Mock mode needs no credentials or network after installation. Files are saved under `.engine/artifacts/` by default. Stop the server with Ctrl+C.

The commands create and use a project-local `.venv` on Linux. The same commands are shell-neutral for macOS Terminal and Windows PowerShell. Native macOS and Windows execution has not been verified. The load sampler uses Linux `/proc`. The first dependency install requires network access or a populated cache.

<details><summary>Local Ollama, configuration and Docker</summary>

With Ollama running locally, pull the measured model:

```bash
ollama pull qwen2.5:0.5b
```

Set `ENGINE_PROVIDER=ollama` and `ENGINE_MODEL=qwen2.5:0.5b` in a local `.env` and restart the same server command. The native adapter defaults to loopback port 11434. Use a separate `ENGINE_DATA_DIR` for each provider configuration. [.env.example](.env.example) lists timeouts, retry policy, concurrency and SSE capacity.

For the tested container path, use Docker with BuildKit. Run each command on one line in your terminal:

```bash
docker build -t agentic-ai-system:v2 .
docker volume create agentic-ai-data
docker run --rm --name agentic-ai-system -p 127.0.0.1:8000:8000 -v agentic-ai-data:/data agentic-ai-system:v2
```

One worker owns the volume. Stop the service before copying the entire data directory for backup. Finish or cancel pending runs before changing the evidence contract. [Deployment and rollback](docs/RELEASE_READINESS.md)

</details>

## Dashboard

| Inspect | What to look for in the actual application |
|---|---|
| [Configure a workflow](docs/assets/dashboard.png) | Workflow selection, question and supplied document before submission. |
| [Watch execution](docs/assets/dag-execution.png) | Independent source nodes are running while their dependent nodes wait. SSE updates drive the trace. |
| [Inspect an interrupted run](docs/assets/recovery.png) | A real server was killed after its first source attempt. The restarted server completed attempt two on the same SQLite state. |
| [Review an export](docs/assets/approval-flow.png) | The persisted gate displays the proposed content before any file write. |
| [Read a completed report](docs/assets/completed.png) | The writer inspector shows actual mock output and task metrics. The history player replays past states. |

## Architecture

```mermaid
flowchart TD
  UI[Operator dashboard] <-->|JSON and SSE| API[FastAPI]
  API --> P[Trusted planner]
  P --> E[Asyncio DAG engine]
  API --> E
  E <--> DB[(SQLite checkpoints and events)]
  DB --> API
  E --> A[Registered agents]
  A --> M[Mock or model provider]
  E --> G[Approval gate]
  G --> T[Local export tool]
```

The report template constructs the following graph. Validation independently receives the original retrieval checkpoints and the writer's output. Export depends on both writing and validation. [Planner](planner.py) · [Validator](agents/validator.py)

```mermaid
flowchart TD
  A[Source 1] & B[Source 2] --> C[Analyze]
  C --> W[Write]
  A & B & W --> V[Validate]
  W & V --> X[Approve and export]
```

<details><summary>Seven implementation diagrams · attempts, states, recovery, replay, approval, providers and retries</summary>

**1. Agent attempt.** Kahn's algorithm validates and topologically orders the graph in O(V + E). The scheduler scans durable state for eligible children. A per-run task limit and a shared semaphore bound asynchronous work across runs. Dependency outputs feed a registered handler under a deadline. [Graph validation](utils/graph.py) · [Scheduler](orchestrator.py)

```mermaid
flowchart TD
  R[Parents succeeded] --> S[Run has capacity]
  S --> P[Acquire global permit]
  P --> C[Checkpoint attempt start]
  C --> H[Await registered handler]
  H --> V[Revalidate output]
  V --> J[Commit outcome and event]
```

**2. Task states.** A failed prerequisite skips its descendants while a healthy sibling can continue. Explicit cancellation settles unfinished nodes and interrupts active coroutines. Completed external effects persist. [State schemas](task.py)

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> waiting_approval
  waiting_approval --> pending: approved
  waiting_approval --> failed: denied
  pending --> skipped: failed prerequisite
  pending --> running
  running --> succeeded
  running --> failed
  running --> retry_wait
  retry_wait --> running
  pending --> cancelled
  running --> cancelled
  retry_wait --> cancelled
  waiting_approval --> cancelled
```

**3. Persistence and recovery.** SQLite WAL transactions pair task state with events. A file lock limits ownership to one process. A compatible restarted engine preserves finished nodes and recovers ordinary attempts within budget. [Store](utils/state.py) · [Process test](verification/test_system.py)

```mermaid
flowchart TD
  DB[(Persisted run)] --> K{Runtime key matches?}
  K -->|No| P[Park unfinished run]
  K -->|Yes| R{Interrupted attempt?}
  R -->|No| S[Continue from saved state]
  R -->|Ordinary| B[Retry if budget remains]
  R -->|Sensitive tool| U[Fail with unknown outcome]
```

**4. Streaming.** Each reader owns its cursor. Numeric event IDs allow independent replay. After draining terminal events the stream ends. [SSE implementation](streamer.py)

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as HTTP stream
  participant D as SQLite
  B->>A: Connect with Last-Event-ID
  A->>D: Read committed rows after cursor
  D-->>A: Ordered events
  A-->>B: update with ID and JSON
  A-->>B: end after terminal journal drains
```

**5. Human approval.** A waiting export consumes no attempt slot. Only the trusted registry defines the tool and the operator resolves the persisted gate. Repeated decisions conflict. [Tool](agents/tools.py) · [HTTP tests](tests/test_http.py)

```mermaid
flowchart TD
  V[Validated report] --> P[Persist waiting approval]
  P --> Q{Operator decision}
  Q -->|Approve| E[Make export runnable]
  E --> F[Write local artifact]
  Q -->|Deny| D[Fail export]
```

**6. Provider boundary.** Each adapter supplies evidence classifications. The writer uses source quotations and keeps source recommendations separate. The API-compatible path has loopback transport evidence only. [Adapters](agents/providers.py) · [Evidence](agents/evidence.py)

```mermaid
flowchart TD
  R[Retrieve numbered lines] --> M[Deterministic mock]
  R --> O[Native Ollama]
  R --> C[Compatible HTTP API]
  M & O & C --> V[Validate labels and source IDs]
  V --> A[Analyze selected evidence]
```

**7. Retry and failure.** Ordinary retryable errors consume an attempt and schedule a persisted retry deadline. Backoff releases its slot. The delay doubles per attempt up to the configured cap. Sensitive tools have a stricter policy. [Retry policy](task.py) · [Fault tests](tests/test_engine.py)

```mermaid
flowchart TD
  F[Attempt failure] --> Q{Retryable ordinary work?}
  Q -->|No| T[Terminal failure]
  Q -->|Yes| B{Budget remains?}
  B -->|No| T
  B -->|Yes| W[Persist capped backoff]
  W --> R[Schedule at deadline]
```

</details>

## Capabilities and stack

| Feature | Implementation | Practical benefit | Status |
|---|---|---|---|
| Parallel workflows | Asyncio DAG, validated graph, two concurrency limits | Overlap independent I/O under load | Implemented |
| Durable history | SQLite transactions and SSE cursors | Resume inspection after disconnect or restart | Implemented |
| Local file export | Trusted tool, validated report, one approval decision | Inspect the exact proposed action | Implemented |
| Evidence-grounded reports | Bounded line classification and exact quotations | Trace a statement back to its source | Implemented, operator-reviewed |
| All-line semantic verifier | Separate two-pass research implementation | Measured effect on evidence selection | Experimental, rejected |
| Hosted-model validation | Compatible HTTP adapter | Possible future provider evaluation | Proposed research |
| Multiple operators or hosts | No tenant identity or distributed coordinator | Outside the deployment boundary | Unsupported |

**Backend** Python, FastAPI, Pydantic, Uvicorn and HTTPX. **Orchestration** trusted Python templates and asyncio, independent of LangChain, CrewAI and AutoGen. **Persistence** SQLite and FileLock. **Language models** optional native Ollama or compatible endpoint. **Frontend** HTML, CSS, JavaScript and EventSource. **Testing** pytest, coverage.py and Playwright. **Packaging and tooling** Docker, uv, Ruff, mypy, pip-audit and GitHub Actions. [Locked dependencies](uv.lock) · [Container](Dockerfile) · [Workflow](.github/workflows/ci.yml)

## Try a workflow

Choose **Run example** with one of the three supplied workflows. These are excerpts from recorded **deterministic mock** reports. [Inputs](examples/sources.json) · [Complete outputs](docs/evidence/independent/mock-original.json)

| Example input | Execution behavior | Actual quoted finding |
|---|---|---|
| Compare campus solar and offshore wind | Two source reviews join at Analyze | `[source-1:2] Rooftop solar production is highest during daylight and varies with shade.` |
| Review the document-indexing incident | One source flows through Write and Validate | `[source-1:2] At 09:10 a document-indexing worker backlog crossed 6,000 jobs.` |
| Prepare a weekly reliability brief | Two notes, validation and an export decision | `[source-2:2] Three tickets reported delayed exports.` |

For rejection, run the report again and deny its export. The task records `approval_denied`. For the interruption demo, the process test kills a real Uvicorn child after `attempt_started`. Restart produces `task_interrupted`, then a successful second source attempt. [Timed demo](docs/DEMO_GUIDE.md) · [API, example frames and fault commands](docs/OPERATOR_REFERENCE.md)

## Benchmarks

![Median elapsed time by concurrency width on the synthetic I/O graph](docs/assets/benchmark.svg)

On Linux x86-64, Python 3.12.15 and SQLite 3.53.1, the benchmark ran 16 independent 40 ms simulated waits followed by one join. After one warm-up pair it measured nine pairs. Median elapsed time fell from **791.812 ms to 231.648 ms** as width increased from one to four. This measures overlap of cooperative I/O plus scheduling and journaling overhead. Model inference, network latency, disk speed and CPU contention can produce different results. [Harness](benchmarks/run.py) · [Raw samples](docs/evidence/independent/revised-scheduler.json)

```bash
uv run --locked python -m benchmarks.run scheduler
uv run --locked python -m benchmarks.load
```

## Verification

Locally the reviewed candidate passed the three-version test matrix, browser approval and abrupt-restart tests, Ruff and strict mypy. The load sampler and the container recreation smoke test exercise separate boundaries. Hosted GitHub Actions passed all three quality jobs and the container job for both the reviewed candidate and the published portfolio supplement. This README redesign has local checks only. [Candidate CI](https://github.com/Apshaxma/agentic-ai-system/actions/runs/46404201939) · [Portfolio CI](https://github.com/Apshaxma/agentic-ai-system/actions/runs/46478615419)

<details><summary>Reproduce the test matrix and container smoke check</summary>

Run the following for each supported interpreter, substituting 3.13 and 3.14 for 3.12. The coverage figures above are from the 3.12 run. Unit and regression tests cover graph validation, evidence handling, providers and failure transitions. HTTP integration tests exercise the approval and streaming contracts. The browser/process suite uses real servers.

```bash
uv run --locked --python 3.12 pytest --cov --cov-branch --cov-report=term-missing --cov-fail-under=85
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked --group browser playwright install --only-shell chromium
uv run --locked --group browser pytest verification -q
docker build -t agentic-ai-system:v2 .
python3 verification/container_smoke.py agentic-ai-system:v2
```

[Suite](tests) · [System checks](verification) · [Coverage configuration](pyproject.toml)

</details>

## Model results

In the release audit, native Ollama Qwen2.5 0.5B recovered 14/15 original anchors. All ten held-out workflows ran to completion, but only **2/10 answers were complete**, with 9/13 required records recovered. Offline mock mode scored 7/10 complete on those same cases. The live weekly brief included `[source-1:1] Synthetic reliability log` as a finding and omitted the two maintenance alerts. [Live reports](docs/evidence/independent/ollama-original.json) · [Audit evaluation](docs/EVALUATION_REPORT.md)

A later controlled CPU-only study used 30 new synthetic workflows. The experiment tested whether rechecking every line for source role and relevance could improve on the release candidate's bounded recheck of omitted or uncertain lines.

| Final metric · same local 0.5B model | Reviewed | Revised verifier |
|---|---:|---:|
| Complete answers | 7/30 | 6/30 |
| Required evidence | 33/45 | 12/45 |
| Unsupported factual findings | 10/57 | 0/2 |
| Unsupported claims across roles | 10/63 | 8/21 |
| Valid citation references | 63/63 | 21/21 |
| Median latency | 4.98 s | 9.26 s |
| Peak sampled model-server memory | 1.64 GiB | 1.62 GiB |

![Required evidence recovered fell from 33 to 12 of 45 records](docs/assets/model-evaluation.svg)

The verifier could retract a correctly extracted fact by labeling it unrelated. An exact quotation could also be misrepresented as a recommendation. Its zero unsupported factual findings came from just two emitted facts. The experiment sacrificed recall, increased latency and reduced full-task success. **The release retains the reviewed selector.** The single author-labeled set, sampled memory and two-core local CPU constrain interpretation. [Experimental design, traces and findings](docs/EXPERIMENTAL_LEARNINGS.md)

## Security and limits

Run **one trusted operator, one worker and one local data directory**, bound to loopback. This prototype requires supervision. Source text is untrusted, and prompt injection can influence which lines the model selects. Trusted code controls handlers and tool paths. HTTP host/origin checks, typed inputs, bounded bodies, attempt deadlines and capped live runs/readers limit exposure. They provide no multi-user authentication. Trusted extensions run with process privileges. Checkpoints and artifacts contain plaintext.

Keep credentials in environment variables or a private ignored `.env`. Hosted providers receive submitted text and can incur charges. Hosted model compatibility remains unverified. Inspect missing evidence and source roles before approving. If a tool's outcome is uncertain, inspect the artifacts before attempting another export. [Security review](docs/SECURITY_REVIEW.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md)

## Roadmap and documentation

**Completed:** local scheduling, checkpoints, SSE replay, approval, bounded retries, offline workflows and native Ollama evaluation. **Research candidates:** isolate relevance decisions from role classification, compare local models on independently labeled data, expand blind benchmarks and evaluate a hosted endpoint with authorized credentials. Development closed with the existing candidate.

<details><summary>Repository map</summary>

```text
app.py             HTTP boundary and application lifespan
planner.py         Trusted workflow templates
orchestrator.py    Scheduling, admission, attempts and recovery
task.py            Workflow, policy, input and output schemas
streamer.py        Journal-to-SSE adapter
agents/            Evidence, provider adapters, handlers and export tool
utils/             DAG validation, checkpoint store and logging
index.html         Operator dashboard
static/            Browser code and styles
examples/          Bundled source notes
benchmarks/        Scheduler, load and evaluation harnesses and cases
tests/             Engine, planner, evidence, HTTP and provider tests
verification/      Browser, process-restart and container smoke checks
docs/              Architecture, audit, evidence and operator guides
```

</details>

[Architecture and design decisions](docs/architecture.md) · [Independent audit](docs/INDEPENDENT_AUDIT.md) · [Security review](docs/SECURITY_REVIEW.md) · [Evaluation report](docs/EVALUATION_REPORT.md) · [Experimental findings](docs/EXPERIMENTAL_LEARNINGS.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md) · [Learning guide](docs/LEARNING_GUIDE.md) · [Interview preparation](docs/INTERVIEW_PREPARATION.md) · [Demo guide](docs/DEMO_GUIDE.md) · [Release readiness](docs/RELEASE_READINESS.md)

## Author and license

Apshaxma is a B.Sc. Artificial Intelligence and Machine Learning graduate from Tata Institute of Social Sciences, Mumbai, building engineering portfolio projects. OpenAI Codex contributed substantially to design, implementation, testing, evaluation tooling and documentation. [GitHub profile](https://github.com/Apshaxma) · [Development disclosure](docs/AI_ASSISTANCE.md)

The rights holder has not selected a repository license. The existing notice records the project's status. Dependencies retain their own terms. [License notice](LICENSE)
