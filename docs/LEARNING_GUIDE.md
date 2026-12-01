# Learning guide

## Trace one request

1. Start in `app.py`. FastAPI validates the JSON envelope and `LocalRequestBoundary` enforces host, origin and body rules. The application lifespan creates one HTTP client, checkpoint store and engine.
2. Follow `planner.py` to construct a `Workflow` from the selected template. Open `examples/sources.json` to see the data supplied in mock mode.
3. Read `task.py` and `utils/graph.py`. The schema validates values and payload shape. Graph validation checks relationships such as duplicate IDs, unknown parents and cycles.
4. Step through `Orchestrator.submit` and `_drive`. Submission stores the graph before starting a scheduler coroutine. The scheduler chooses ready nodes from durable state.
5. Inspect `agents/base.py` and `agents/__init__.py` for the extension contracts and registry. `agents/retriever.py` delegates to a provider in `agents/providers.py`. The analyzer groups evidence, the writer formats it, and the validator checks report sections. `agents/tools.py` contains the approved local export.
6. Inspect `utils/state.py` and `utils/logger.py`. State and event writes are atomic. Logs contain transition metadata. Text and source evidence remain in the local database.
7. Open `streamer.py` and `static/app.js`. SSE delivers committed events. The browser draws dependencies, renders a selected historical frame, and uses separate request endpoints to approve or cancel.
8. Read `config.py`, `pyproject.toml`, `Dockerfile` and the workflow CI file. Environment settings are validated, the dependency graph is locked, and the container uses one worker. Finish with the failure tests and the paired benchmark in `benchmarks/run.py`.

## Draw the graph from scratch

A vertex is work. A directed edge from A to B makes A a prerequisite of B. In a directed acyclic graph, repeatedly following arrows eventually stops. If the graph contained a loop, a node on that loop would need to finish before it could start.

An indegree is the number of edges entering a vertex. For Kahn's algorithm, count incoming edges and enqueue every zero-indegree vertex. Remove the first queued vertex, append it to the order, and decrement its children's counts. Any child that reaches zero joins the queue. A valid graph produces an ordering with each prerequisite before its dependent. A nonempty remainder means a cycle exists somewhere in that remainder. A blocked vertex may sit downstream of a cycle without belonging to the cycle itself.

The topological ordering is a proof that the workflow can be scheduled. It gives no timing guarantees. At runtime, a two-task branch may finish and unlock its child while a different root still runs.

**Rebuild exercise.** Implement the algorithm on tuples of `(task, dependencies)`. Draw a diamond and pass the input in reverse order. Add a self-loop and an unknown identifier. Explain how each vertex and edge is visited a bounded number of times.

## Concurrency starts with suspension

An AsyncIO coroutine can suspend at an await point so the event loop can advance other coroutines. Overlap makes a difference when tasks spend time waiting for network responses. CPU-heavy computation inside that loop prevents other coroutines from progressing until it yields.

A semaphore manages a fixed number of permits. Entering its async context waits for a permit. Leaving the context returns the permit, including when the attempt is cancelled. In this engine, scheduled jobs are bounded per run. The semaphore separately bounds active attempts across all runs. Retry delay and operator approval happen outside the semaphore, so other ready work can proceed.

**Rebuild exercise.** Write three coroutines using an event as a gate. Await the first completed task and immediately launch its dependent. Gate one unrelated root to prove the dependent can proceed. Add a shared semaphore of size one and count active attempts across two graphs. Release the gate only after making a meaningful assertion.

## State and failure

A state machine names the legal states and edges. A retry moves `running → retry_wait → running` and increases the attempt count only when another attempt begins. This distinction matters during a process kill. The checkpoint says whether the provider call could have started. A stale write from a previous state is rejected.

Backoff schedules delays that grow geometrically. Each delay is `min(max_delay, base_delay × 2^(attempt−1))`. A transient timeout can spend the remaining attempt budget. Invalid schema data and terminal upstream errors fail immediately. The persisted wall-clock timestamp survives restarts. Attempt latency uses a monotonic performance counter so ordinary clock adjustments do not affect the duration calculation.

A checkpoint is a durable account of work accepted up to a boundary. A single SQLite transaction writes the current task state and matching journal record. On restart the engine resumes unfinished work and trusts committed successful outputs. A side effect outside SQLite can finish after its attempt checkpoint and before the success checkpoint. Exactly-once external effects require cooperation from the external system, often an idempotency key or a transaction shared with the effect.

**Rebuild exercise.** Implement the state-transition map and a test that rejects `pending → succeeded`. Fail an agent once, capture the retry deadline, and restart before it expires. Then interrupt an approved mock tool after recording its start. Explain why automatic retry would be unsafe.

## Durable streaming

Server-Sent Events use an HTTP response that stays open. Each blank-line-delimited frame can carry an event name, ID and one or more data lines. Heartbeats are comments. A client reconnects with the last event it processed. The server reads later rows from the journal and continues from that cursor.

Completing one GET request does not consume a journal entry. Two clients can each see the same history. A reducer can fold events into task statuses for any prior frame. Persisted output becomes visible in the replay after the success event. SSE has one direction, so approvals and cancellation use separate POST requests.

**Rebuild exercise.** Create an event endpoint with writes numbered in SQLite. Run two clients with different cursors and assert both receive the correct suffix. Disconnect one while the run is still active. After reconnecting, compare its observed events with the full timeline. Add a heartbeat and demonstrate why it has no event ID.

## Extend and evaluate

- Implement a `CountLinesAgent` which accepts typed inputs and returns a typed output. Register it in a new local Python composition root. Test that malformed output fails the node without running descendants.
- Implement a sensitive test tool that records calls to an in-memory list. Prove no invocation occurs before approval and that denial leaves the list empty.
- Benchmark widths one and four on both a chain and a fork-join graph. Before measuring, predict the critical path, the longest weighted path through the DAG. Compare the prediction with wall-time medians and explain overhead.
- Review one real model output against a source by hand. Annotate factual agreement, omissions and unsupported claims independently of the validator's heading checks. Add a fixture representing a new type of failure and keep the baseline result.

## Test your understanding on a real run

Use the [report demonstration](DEMO_GUIDE.md). Before clicking approval, predict which tasks would run again after a restart. Compare that prediction with the interruption assertions in the [process test](../verification/test_system.py). Then grade a completed answer against the original source lines: check whether each citation resolves, whether each line answers the question, and which required lines are absent. Those three checks explain why an engine can succeed while its report fails.
