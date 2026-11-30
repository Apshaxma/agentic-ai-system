# Final engineering audit

November 30, 2026. Reviewed the `upgrade/v2` branch against baseline `21aeaadc0f81299ba4858429f4438a6f00db6be2`. This is a project self-assessment based on the checks below. Source paths are relative to the repository root.

| Area | Baseline | Final | Evidence and remaining gap |
|---|---:|---:|---|
| Functionality | 5/15 | 14/15 | `planner.py` and `examples/sources.json` define three runnable demos. `tests/test_http.py` verifies reporting, callback-free SSE replay, cancellation, approvals and run-specific results. Three local-model workflows completed. The hosted compatible adapter was verified only against an HTTP mock. |
| Architecture and code quality | 6/15 | 14/15 | `task.py` defines contracts. `utils/graph.py` validates and sorts graphs. `orchestrator.py` runs independently of FastAPI. `agents/base.py` exposes agent and tool protocols. Strict mypy passed. Synchronous SQLite access and repeated readiness scans suit the bounded local workload, with scaling cost at higher volume. |
| Technical depth and originality | 7/15 | 15/15 | The repository implements Kahn ordering, completion-driven scheduling, global and per-run concurrency bounds, durable attempts, approval, recovery and cursor replay. `tests/test_engine.py` verifies runtime readiness and failure behavior. `verification/test_system.py` verifies abrupt process recovery. No orchestration framework is a dependency. |
| Testing and reliability | 4/15 | 14/15 | 40 tests passed on each of Python 3.12, 3.13 and 3.14. Two real-system tests passed. Combined coverage with branch tracking enabled reached 97.30%. Checks cover malformed graphs, provider failures, timeouts, backoff, failure isolation, restart, approval, cancellation, and SSE. Storage write failures and long-duration run reliability remain untested. |
| Evaluation and reproducibility | 2/10 | 8/10 | `uv.lock`, supplied fixtures, scripts and raw results make the experiments repeatable. The scheduler benchmark uses nine paired samples with heap measurements. Live Ollama ran three examples with actual latency and token data. The dataset is small, the live evaluation has one trial per workflow, and term matching misses factual nuance. |
| Security and privacy | 2/10 | 8/10 | `app.py` restricts hosts, mutating requests and body sizes. `static/app.js` renders untrusted text literally. `agents/tools.py` constrains local exports and requires approval. Dependency audit and Gitleaks found no issues in their scanned scope. The service is single-operator, stores plaintext, and trusts in-process extensions. |
| Documentation | 5/10 | 9/10 | `README.md`, architecture diagrams, operational guidance, learning and interview guides, and AI attribution explain setup and trade-offs. The existing upstream license status is recorded; a rights holder still needs to choose any license grant. |
| Deployment and CI/CD | 1/5 | 4/5 | Locked, digest-pinned container built and ran locally as UID 10001, including recovery of a completed run after container recreation. The Actions workflow passed static lint and covers a Python matrix, browser, dependency audit and build. Hosted GitHub Actions execution remains unverified. |
| User experience | 2/5 | 4/5 | The dashboard shows the live graph, exact approval preview, task state, telemetry, output and history playback. Chromium verified a desktop and a 390-pixel viewport. Cross-browser and assistive-technology behavior remain unverified. |
| **Total** | **34/100** | **90/100** | **56-point increase under the same categories.** |

## Verification record

| Check | Result |
|---|---|
| Ruff lint and format, strict mypy, Node syntax, UV lock validation | Passed. Mypy checked 18 source files. |
| Python 3.12.15 unit and ASGI integration suite | 40 passed. Combined coverage with branch tracking enabled was 97.30%, including 96% for `orchestrator.py`, 100% for `utils/graph.py` and 93% for `utils/state.py`. |
| Python 3.13.16 and 3.14.4 | 40 passed on each. |
| Playwright 1.65.2 and Chromium Headless Shell 159 | Two real-system tests passed. One drives approval, export, history, replay, and safe rendering. One kills Uvicorn mid-attempt, restarts it, and resumes SSE at the saved cursor. |
| Dependency and secret scans | `pip-audit` 2.10.1 found no known vulnerabilities in the locked runtime set or the combined set including development and browser tooling. Gitleaks 8.30.1 found no leaks in the scanned Git history. Operating-system image packages were outside these scans. |
| GitHub Actions syntax and build | Actionlint 1.7.11 accepted the workflow locally. Docker 29.10.1 built the image. Loopback smoke check observed a successful terminal SSE event. A reopened container with the same named volume returned the prior completed checkpoint. |
| Scheduler benchmark | Median 843.610 ms at width one versus 247.983 ms at width four, a 3.402× speedup. Tracked Python heap medians were 141,340 and 140,574 bytes, respectively. |
| Model evaluation | Mock matched 15/15 fixture anchors. Local Qwen2.5 0.5B through Ollama matched 12/15 and generated an unsupported recommendation in one case. Both providers completed all three workflows. Raw reports, token counts, samples, and methodology are in `docs/evidence/` and `docs/EVALUATION.md`. |

## Design choices and remaining work

- Dynamic execution means that ready nodes start as dependencies settle. Workflow definitions are fixed at submission. The HTTP API offers trusted templates, and the Python API accepts custom validated DAGs.
- A local SQLite writer and OS process lock keep recovery simple. Database maintenance, retention automation and multi-operator hosting are outside the verified scope. External effects can outlive an interrupted tool attempt. The engine preserves uncertainty and avoids automatic replay of that attempt.
- The report validator checks structure. The measured Ollama omission illustrates why evaluating factual agreement needs a larger reviewed set and a rubric for unsupported claims.
- Start additional verification with hosted CI, another browser and a broader model fixture set. Add authorization and data isolation before serving multiple operators. A rights holder can select a license separately from this upgrade.
