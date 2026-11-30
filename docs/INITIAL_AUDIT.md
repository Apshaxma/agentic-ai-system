# Initial audit

Baseline `21aeaadc0f81299ba4858429f4438a6f00db6be2`, November 30, 2026. History has two commits. `7cbf421` introduced the implementation and `21aeaad` added three screenshots. No license grant, build workflow, container, dependency lock, or deployment automation was tracked.

| Area | Score | Evidence at baseline |
|---|---:|---|
| Functionality | 5/15 | FastAPI serves the dashboard and starts a four-stage pipeline. `planner.py` always emits one linear chain. `agents/writer.py` inserts Tesla, OpenAI and a validation-success footer for unrelated queries. |
| Architecture and code quality | 6/15 | Specialized Python modules and injected execution state are sound starting points. `orchestrator.py:25` creates provider clients at import time. `utils/batching.py:42` recursively resolves dependencies without cycle or missing-reference handling. `utils/state.py:40` linearly scans task IDs. Batch barriers delay otherwise ready work. |
| Technical depth and originality | 7/15 | The orchestration, dependency levels, SSE framing and retry helper are custom. Static batches, permissive transitions and one linear example leave key behavior undemonstrated. |
| Testing and reliability | 4/15 | 23 of 32 tests passed. All nine `tests/test_planner.py` cases reference absent private methods. There are no HTTP, provider-outage, cancellation or restart tests. |
| Evaluation and reproducibility | 2/10 | `requirements.txt` pins top-level packages. `docs/postmortem.md` claims a speedup without measurements. There is no offline fixture, transitive lock or evaluation harness. |
| Security and privacy | 2/10 | A sample env file and ignored `.env` exist. `index.html:323` assigns untrusted Markdown-derived HTML into the DOM with an unpinned CDN parser. `app.py:29` enables wildcard CORS and `:38` stores one globally visible latest run. Query and raw exception text reach logs/events. |
| Documentation | 5/10 | README startup instructions, architecture and postmortem exist. The README and architecture describe batch/recovery behavior that the stock planner or runtime does not demonstrate. |
| Deployment and CI/CD | 1/5 | A Uvicorn entry point and health route exist. There is no CI, container or deploy verification. |
| User experience | 2/5 | Dashboard accepts a query and streams progress. The queue has one consumer, results use global state, and the browser cannot reconnect or inspect dependencies. |
| **Total** | **34/100** | |

## Runtime observations

- CPython 3.12.15 on Linux. Installed the original pins into an isolated virtual environment. `python -m pytest` reported 23 passed and 9 failed with `AttributeError` for `Planner._parse_json` and `Planner._build_tasks`.
- Using FastAPI TestClient, `/`, `/health` and `/result` returned 200. A solar-versus-offshore-wind query with deliberate failure injection disabled and no local Ollama service retried retrieval three times. The analyzer was skipped, but its dependent writer and validator ran. SSE emitted `[DONE]`, and the 1,694-character result contained the hardcoded Tesla comparison. `orchestrator.py:133` checks failed IDs and overlooks skipped ancestors.
- `task.py:58` permits arbitrary state transitions. `utils/retry.py` defaults to retrying every exception type and only the retriever uses it. `agents/retriever.py:23` retains every simulated-failure identifier and enables simulation by default in `config.py`.
- `streamer.py:20` drains a destructive queue without event IDs, replay or heartbeats. `app.py:126` launches a background task without keeping a handle. `agents/validator.py` checks formatting and a LinkedIn section, with no factual validation. The retriever uses model knowledge and has no external retrieval tool.
- The original FastAPI installation resolved Starlette 0.37.2. It predates the patched version for GHSA-f96h-pmfr-66vw, a multipart denial-of-service advisory whose route prerequisites were absent from this app. This is a dependency finding, not an assertion that the baseline route is affected. [Upstream advisory](https://github.com/encode/starlette/security/advisories/GHSA-f96h-pmfr-66vw)
- A tracked-file pattern check for common API tokens and private-key headers had no matches. This limited check cannot establish the absence of secrets. The sample Ollama key is a placeholder.
- A later `pip-audit` pass against the exact baseline environment reported 18 advisory rows across three packages, covering nine distinct IDs after duplicate records were grouped. It flagged pytest 8.2.0, python-dotenv 1.0.1 and Starlette 0.37.2. This scan describes known dependency findings for the resolved baseline environment.
