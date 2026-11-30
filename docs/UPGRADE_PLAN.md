# Upgrade plan

## Problem and users

Students and engineers need to inspect what runs concurrently, what failed, what can safely resume, and what a model was allowed to do. Deliver a local single-operator engine that runs without paid credentials. Preserve the research-to-report path, specialized agents, Ollama support and streamed progress.

| Milestone | Design | Acceptance evidence |
|---|---|---|
| Execution core | Immutable validated DAG specifications, Kahn validation, completion-driven scheduling, AsyncIO, SQLite state and event transactions | Reject cycles and invalid references, start a child before an unrelated slow root finishes, cap concurrency, propagate skipped states |
| Reliability | Attempt deadlines, classified retries with capped exponential backoff, cancellation and restart reconciliation | Inject timeouts and restarts, preserve succeeded nodes, test exhausted budgets and cancellation |
| Extensions | Typed Python agent and tool registries, deterministic mock, native Ollama and Chat Completions adapters | Validate boundary inputs and outputs, simulate HTTP outages, show real response usage when the provider reports it |
| Safety and observability | Trusted workflow definitions control tool access, persistent approval, sanitized events, plain-text rendering | Show approval, denial, repeat decisions and interrupted tool handling, and replay identical ordered event IDs |
| Demo and release | Research, document analysis and report workflows, interactive DAG, lockfile, CI, local container, mentorship | Run an offline browser flow, measure sequential and concurrent runs with the same workload, document model-evaluation limits |

The planner is deterministic and plans a fixed graph per execution. Readiness changes dynamically when dependencies settle. The service runs in a single process with one SQLite data directory. A per-run task limit and a process-wide semaphore bound concurrency. This design keeps transactions, cancellation and approval ownership in one process. External side effects cannot be made atomic with SQLite checkpoints, so an interrupted sensitive operation is reported as uncertain and is never automatically repeated.

Aim for 85% branch-aware coverage of the core modules, with direct assertions on durable behavior. Measure wall time and memory on the same local fixture and disclose environment and sample size. Evaluate mock workflow outputs against fixture assertions without treating the result as model accuracy. Record live-provider, browser, build and security verification separately.
