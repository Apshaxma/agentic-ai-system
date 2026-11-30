# Architecture

The engine is a Python library composed by an optional local FastAPI application. The planner and registry decide what may execute. The scheduler decides when it can execute.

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

## Scheduling and state

`utils/graph.py` indexes nodes by ID, builds child lists, counts incoming edges, and processes zero-indegree vertices in queue order. Each edge is visited once. Time and memory are `O(V + E)`. The graph rejects duplicate or missing IDs and detects a cycle when the queue exhausts before every vertex is emitted.

`orchestrator.py` scans the ordered graph after task completion, approval, or a retry deadline. A node starts as soon as every direct prerequisite succeeds and capacity permits. The earlier batch barrier is gone. A failed, skipped, or cancelled prerequisite skips the dependent node and the effect propagates through the graph. Independent branches continue. A scan costs `O(V + E)` plus checkpoint deserialization. Workflows are bounded at 48 nodes. The scheduler favors simple whole-graph readiness scans over maintaining a second, mutable dependency index. Under many completions the scan cost repeats.

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> WaitingApproval
    WaitingApproval --> Pending: approved
    WaitingApproval --> Failed: denied
    Pending --> Running
    Pending --> Skipped: prerequisite unavailable
    Running --> Succeeded
    Running --> RetryWait: transient failure
    RetryWait --> Running: deadline elapsed
    Running --> Failed: terminal error or budget exhausted
    Pending --> Cancelled
    Running --> Cancelled
    RetryWait --> Cancelled
    WaitingApproval --> Cancelled
```

Each run bounds the number of scheduled job coroutines. The process-wide semaphore caps active attempts across runs. Retry sleep and approval hold no attempt permits. AsyncIO deadlines interrupt cooperative I/O. The engine can settle or park a run without leaving a worker attached to its approval wait.

## Checkpoint and recovery

SQLite stores immutable workflow definitions, a task checkpoint per node, and the append-only event journal. Every transition and its journal event share one transaction. Task checkpoint updates compare the previous serialized value before writing. A native OS file lock guards each data directory against multiple processes. WAL and full SQLite synchronization are enabled. Exported files have their own filesystem durability boundary.

On startup, unfinished runs with a matching engine evidence contract and provider settings resume. Earlier pending evidence contracts park for operator review. Succeeded tasks retain their results and never rerun. An interrupted attempt consumes the recorded attempt. A remaining budget permits an ordinary agent attempt to restart. An exhausted budget fails the task. A recorded retry keeps its deadline. A tool that required approval and had already started fails with `tool_outcome_unknown`. Inspect its effects before initiating a new tool operation. An approval accepted before any attempt starts stays valid for that exact persisted graph and input. Configuration changes to registered tool code during a pending approval require operational care and a separate instance or data directory.

Explicit cancellation persists node and run cancellation together before cancelling the run coroutine. A running tool retains an unknown-outcome error. Transition logs are emitted after the SQLite commit. It prevents new attempts. Cooperative cancellation does not revert already committed output or external effects. Graceful process shutdown cancels coroutines and leaves their checkpoints recoverable.

## Input, output, and approval boundaries

Agent input and output schemas define size, types, and allowed fields. Dependencies contain only the outputs of direct successful parents. The engine revalidates the returned model. Provider adapters classify failures and report usage when upstream counts exist. They send no tool schema. A provider response is plain data and cannot register a handler, edit the graph, grant approval, or select a URL or path. A trusted tool node receives its first parent's text with an engine-generated run ID and a validated task ID. Remaining parents are prerequisites. The export tool writes only to its operator-configured directory. Trusted Python extensions have the same privileges as the engine process.

The local HTTP boundary restricts host names and cross-origin writes, bounds request bodies, and rejects arbitrary plans. The dashboard uses text nodes for all untrusted data. Host checks and request validation act alongside the single-operator deployment boundary described in [SECURITY.md](../SECURITY.md).

## Event replay

SSE uses named `update` events with numeric IDs and JSON payloads. Multiple clients independently read committed rows after their own cursor. Heartbeat comments keep idle connections alive without advancing the cursor. On reconnection, the browser sends `Last-Event-ID`. A terminal run drains outstanding rows before sending an `end` event. The browser can reconstruct each task's historical state from events and show results from the checkpoint after that result's success frame.

Events carry sanitized failure codes, status, attempt, latency, approval decisions, and available token counts. Stored checkpoints carry source and output text separately. The dashboard can inspect both in a local session. Event replay reads history without invoking agents or tools.

## Reference APIs

- [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)
- [HTTPX asynchronous client and response streaming](https://www.python-httpx.org/async/)
- [Ollama chat request and token counts](https://docs.ollama.com/api/chat)
- [Chat Completions API](https://developers.openai.com/api/reference/resources/chat)
- [FileLock API and platforms](https://py-filelock.readthedocs.io/en/latest/)
- [HTML Server-Sent Events standard](https://html.spec.whatwg.org/multipage/server-sent-events.html)


## Report verification

Retrieval numbers nonempty source lines using their physical positions and keeps complete quotations within an explicit budget. The model classifies records and can revisit withheld material once per attempt. The analyzer joins checked claims by source ID and line. The writer renders factual quotations and source-proposed actions in separate sections. The validator receives the writer output and the original retrieval checkpoints independently. A mismatch fails the validation task and skips the dependent export. See the [evaluation report](EVALUATION_REPORT.md) for the observed semantic error rate.
