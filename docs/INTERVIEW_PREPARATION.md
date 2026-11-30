# Interview preparation

Use a fixture run and one test to support each claim. Explain which changes you can rebuild independently, and credit the agent assistance documented in this repository.

## Beginner

**What are a task, an agent and a tool?** A task is a planned node with dependencies and execution state. An agent is the registered handler that produces a typed result for such a node. A tool is a capability with a separately defined input boundary. The export tool requires an operator decision and writes a local file.

**What is the difference between errors, retries and skipped tasks?** An attempt is one invocation. A transient failure can lead to another attempt. A task fails once its error is terminal or its retry budget is spent. A dependent task becomes skipped when a required prerequisite reaches a terminal state without success. Independent work may still succeed.

**What does mock mode validate?** It exercises the real scheduler, database, SSE, browser, and report pipeline with deterministic source text. The assertions tell you whether those workflows carry fixture evidence through the pipeline. Real model quality requires separate evaluation.

**Why use AsyncIO here?** Provider requests spend time waiting for I/O. An await lets another ready task proceed on the same event loop. AsyncIO offers no automatic speedup for synchronous CPU work.

## Intermediate

**How does Kahn's algorithm find a cycle?** Process only vertices with zero remaining indegree. Each processed vertex removes its outgoing edges. If the queue empties while vertices remain, the remaining subgraph contains a cycle. Sorting plus graph validation costs `O(V + E)` with indexes and child lists.

**Why use two concurrency bounds?** The per-run cap limits scheduled jobs from one graph. The process-wide semaphore limits active attempts across overlapping runs. A retry deadline delays scheduling outside the semaphore. A concurrency limit alone would not cap waiting approvals or live run count, so the service separately bounds nonterminal runs.

**How does SSE resume?** Each event has a journal ID. The browser sends the last processed ID in `Last-Event-ID`. The API sends that run's later events in order. Event IDs can have gaps because they are shared across runs. The dashboard ignores duplicate IDs and closes its client at the terminal frame.

**Why use both schemas and a capability registry?** Schemas constrain fields, types and sizes. The registry and trusted graph govern which actions are reachable. A model can return text claiming tool access, but that text cannot add a callable handler or grant approval. Python extensions still have the runtime privileges of the server.

## Advanced

**Explain exactly-once execution after a crash.** The engine provides atomic checkpoint and event writes. If a process dies after contacting an upstream service but before committing success, recovery may invoke an ordinary agent again. A sensitive tool in that state becomes uncertain and needs investigation. Durable replay of events and exactly-once external side effects are different guarantees.

**Where would this design first hit scaling limits?** Synchronous SQLite snapshots and writes occupy the event loop. Readiness scans are repeated and each stream polls the journal. They are manageable with bounded low-volume workflows. Measure representative wait time, row volume, and loop delay before changing storage or adding distributed workers. A transition to multiple workers would need exclusive claims, fencing and recovery protocols.

**How would you reduce flaky timing tests?** Use synchronization gates and events to establish ordering. Use small timeouts only as failure bounds where possible. Compare persisted logical events for backoff. An isolated subprocess verifies recovery more directly than reinitializing objects in one process.

**How would you evaluate model quality next?** Freeze the model ID, prompt, fixture and expected evidence. Score omissions and unsupported assertions separately. Inspect citations or source links for each claim, add adversarial cases and run multiple trials. Keep evaluator evidence separate from scheduler speed and fixture checks.

## Coding exercises

| Exercise | Deliverable | Acceptance check |
|---|---|---|
| Implement cycle validation | Kahn queue and parent index | Known cycle and missing nodes produce specific failures, and a diamond has valid ordering. |
| Bound shared work | Two DAG runners sharing one semaphore | A fast child starts before an unrelated slow root ends, while total activity stays within capacity. |
| Build a durable event cursor | SQLite event rows and SSE JSON frames | Two listeners independently receive every relevant row, and reconnect returns the correct suffix. |
| Recover an interrupted task | Run and task checkpoints plus retry logic | Succeeded work stays intact and the interrupted attempt spends its recorded budget. |
| Enforce approval | Trusted export node with explicit decision | The tool receives the previewed data only after approval, and denial prevents invocation. |

## Five-minute demonstration

| Time | What to demonstrate |
|---|---|
| 0:00–0:45 | Start the mock server. Describe the DAG and open the Research example. Point out independent source nodes and the analysis fan-in. |
| 0:45–1:35 | Open Write report, then Validate. Show supplied evidence and explain the difference between a heading check and factual verification. |
| 1:35–2:30 | Run the Report example. Inspect the export preview and approve it. Show the file written under the engine data directory. |
| 2:30–3:25 | Select the completed run and scrub the replay timeline. Explain why a second browser can read the same journal without consuming events. |
| 3:25–4:20 | Show the Kahn implementation and the abrupt restart test. Explain the two concurrency limits and the uncertain-tool recovery rule. |
| 4:20–5:00 | Show measured scheduler results and the live Ollama evidence. Name one model omission, one remaining operational limitation, and one extension you would prioritize. |
