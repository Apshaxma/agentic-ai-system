# Upgrade retrospective

The original repository captured a manually orchestrated research report. It already used specialized stages and streamed progress. The baseline demonstrated two failure modes that produced misleading output. A skipped analyzer did not cause its dependents to skip, and the writer inserted a fixed Tesla and OpenAI comparison into every report.

The upgrade preserves named stages and local inference while making completion a property of the persisted task states. A node cannot execute without successful prerequisites. The report uses the current source data and labels the limits of structural validation. Moving failure injection into tests keeps ordinary local examples deterministic.

The significant reliability decision was to combine each checkpoint and trace event in the same transaction. It makes reconnect and process recovery depend on one source of truth. Approval follows the same pattern, with explicit uncertainty when an external effect can outlive a process. The file replacement and SQLite event still occupy separate transactions.

A single process suits deterministic local demos and keeps recovery understandable. The current benchmarks establish concurrency behavior on bounded synthetic I/O. Evidence for multi-tenant operation, distributed coordination, stronger model quality and broader throughput is outside that workload. See the [evaluation](EVALUATION.md) and [final audit](FINAL_AUDIT.md).
