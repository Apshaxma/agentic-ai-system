# Independent engineering audit

**87/100 for the reviewed candidate. Hold the public release.** The scheduler, checkpoint store and permission gate have strong local evidence. A successful workflow still gives a misleading impression of answer quality. Only two of ten held-out local-model answers met the complete task rubric. [Evaluation](EVALUATION_REPORT.md) · [Release decision](RELEASE_READINESS.md)

Reviewed November 30, 2026. The original is `21aeaad`, the requested upgrade is `ba4efdc`, and the implementation reviewed here is `73e523f`. GitHub advertised only `main` at the original revision. The local `upgrade/v2` checkout contained the requested commit. Separate worktrees supplied the original, pinned and revised implementations. The earlier audit documents remain historical records.

## Reconciliation of the two earlier audits

| Prior claim | Independent result |
|---|---|
| Original behavior and 23 passing tests | 23 passed and nine planner tests failed on 3.12.15. The missing methods were `_parse_json` and `_build_tasks`. With simulation disabled and a refused loopback connection, retrieval failed, analysis skipped, and both downstream tasks ran. SSE ended successfully and the 1,694-character result mentioned Tesla for a solar/wind question. With a working local model all four stages succeeded for a museum question and the unrelated Tesla text persisted. |
| Original architecture and safety | The original planner builds one chain. The scheduler batches by dependency level, reads failed IDs, and overlooks skipped ancestors. State and the destructive SSE queue live in memory. The result is global. The original dashboard writes model-derived Markdown to HTML. Logs include user content. Inspect `git show 21aeaad:orchestrator.py`, `utils/batching.py`, `app.py`, `index.html` and `agents/writer.py` at that revision. |
| Upgrade architecture | The original-to-upgrade diff spans 60 files, +5,341/−2,672 lines. The graph, scheduler, store, HTTP transport, provider adapters, permissioned export and browser were substantively replaced. Workflow definitions remain fixed at submission. The DAG scheduler runs with Python and SQLite without importing FastAPI. The default templates operate on supplied material. |
| 40 tests per interpreter and 97.30% coverage | Reproduced on CPython 3.12.15, 3.13.16 and 3.14.4. On 3.12, 776/792 statements and 162/172 branch exits give 938/964 combined, **97.30%**. Branch-only coverage was **94.19%**. `orchestrator.py` reached 96.4% combined, `utils/graph.py` 100%, and `utils/state.py` 92.8%. The historical source list omitted `config.py`. |
| Browser, restart, lint and types | Both real-process tests passed at the pin and on the candidate. Chromium drove approval, text rendering, history and a 390-pixel width. A second test killed Uvicorn after a committed attempt and verified the resumed cursor and attempt count. Pinned Ruff, format, strict mypy (18 files), Node syntax and lock checks passed. Revised mypy checked 19 files. |
| 3.402× scheduler acceleration | The archived medians independently divide to 3.402×. With identical code and nine paired trials, the pin measured 876.399/221.976 ms, **3.948×**. The candidate measured 791.812/231.648 ms, **3.418×**. Heap medians at widths 1/4 were 141,646/140,347 bytes at the pin and 227,011/223,535 bytes on the candidate. These are local fork/join observations with 16 simulated 40 ms waits. |
| Live and mock quality | Reproduced 15/15 mock and 12/15 native Ollama anchors at the pin with the reported Qwen digest. The incident contained **two** unsupported recommendations. Prior prose identified one. All historical headings passed even with unsupported advice. Revised native output recovered all three previously missing anchors but lost the alert-count anchor. |
| Local build, CI and scans | Both images ran as UID 10001 and retained the completed checkpoint and SSE history on a recreated container. Local actionlint accepted both workflows. The lockfile runtime and all-groups Python audits returned no known findings. The original resolved environment produced 18 rows across three packages, nine distinct advisory IDs. Gitleaks reported no matches on the audited Git history. These checks exclude image OS vulnerability scanning. The GitHub Actions runs API returned zero runs for the pinned SHA. |
| 34→90 engineering score | Those numbers correctly sum the previous author's category judgments. The original rubric specifies category maxima and supplies no mechanical conversion from evidence to points. The scoring ledger below discloses the partial-credit decisions used consistently across all three snapshots. |

[Counts, module coverage, model identity and fault tests](evidence/independent/verification.json) · [Pinned timing samples](evidence/independent/pinned-scheduler.json) · [Revised timing samples](evidence/independent/revised-scheduler.json)

## Scoring ledger

Each vector follows the component order in its row. The maximum vector gives the weight of each component. Intermediate credit covers demonstrated subsets. For example, the provider component earns two points for the offline and native local paths. Its third point requires an authorized hosted run. A local compatible endpoint establishes transport interoperability only.

| Original category and component weights | Original | Pinned | Candidate | Evidence for credit and deductions |
|---|---:|---:|---:|---|
| Functionality /15. Runnable workflows 3, useful task answers 3, result retrieval/isolation 2, provider paths 3, controlled export 2, claim provenance 2 | 1+0+1+1+0+0 = **3** | 3+1+2+2+2+0 = **10** | 3+1+2+2+2+2 = **12** | Original successful local provider call and global result. Upgrades execute all three templates and isolate results. Exact approved file contents have an HTTP assertion. The candidate gates citations on source checkpoints. Held-out omissions and unverified hosted behavior cost three points. [HTTP tests](../tests/test_http.py) · [Model results](EVALUATION_REPORT.md) |
| Architecture /15. Boundaries 4, graph contracts 3, state ownership 3, lifecycle/admission 3, storage independence under contention 2 | 2+1+1+1+0 = **5** | 4+3+3+2+1 = **13** | 4+3+3+3+1 = **14** | Original agents/state separate some concerns but the orchestrator builds clients at import. The upgrades separate registry, transport, store and graph. The candidate caps readers and rejects inert engine settings. Synchronous SQLite can delay unrelated event-loop work. [Core](../orchestrator.py) · [Graph tests](../tests/test_planner.py) · [Storage](../utils/state.py) |
| Technical depth /15. Graph algorithm, readiness, restart accounting, side-effect reconciliation, replay (3 each) | 2+1+0+0+1 = **4** | 3+3+3+1+3 = **13** | 3+3+3+2+3 = **14** | Original batching and SSE earn partial credit. Both upgrades prove child-before-unrelated-root scheduling, ordered cursor replay and durable restart. The pin protects interrupted approved tools on restart. The candidate also preserves uncertainty on cancellation and post-effect journal failure. External effect reconciliation still needs operator inspection. [Engine tests](../tests/test_engine.py) · [System tests](../verification/test_system.py) |
| Testing and reliability /15. Suite and matrix, scheduling invariants, dependency/storage faults, process/browser recovery, load/endurance (3 each) | 1+1+1+0+0 = **3** | 3+3+1+3+1 = **11** | 3+3+3+3+2 = **14** | Original batching, state and retry tests pass alongside nine planner failures. The pin tests outage classification and small-scale contention. The candidate adds end-to-end outages, journal rollback, post-effect faults and a 96-run load experiment. Long-duration stability remains unmeasured. [Fault tests](../tests/test_engine.py) · [Load data](evidence/independent/load.json) |
| Evaluation /10. Dependencies/inputs, paired benchmark, live telemetry, semantic grading, independent representative corpus (2 each) | 1+0+0+0+0 = **1** | 2+2+2+0+0 = **6** | 2+2+2+2+0 = **8** | Top-level baseline pins earn one point. Both upgrades lock dependencies and record paired timings and real usage. The revised evaluator scores final text against held-out source IDs and roles. Synthetic labels share an author with the implementation. [Grader](../benchmarks/evidence_quality.py) · [Dataset](../benchmarks/cases/heldout.json) |
| Security /10. Local request boundary 3, effect controls 2, safe rendering/capability separation 2, secret and dependency hygiene 2, retention control 1 | 0+0+0+1+0 = **1** | 1+1+2+2+0 = **6** | 2+2+2+2+0 = **8** | Original ignores local secrets in Git. Host/mutation filters and literal text rendering exist at the pin. The candidate checks origin scheme, requires remote TLS, caps stream admission and records uncertain tool effects. Local callers share authority and plaintext history persists. [Security review](SECURITY_REVIEW.md) |
| Documentation /10. Setup/boundary 3, architecture 3, evidence-backed operations and decisions 3, practiced backup restore 1 | 1+2+0+0 = **3** | 3+3+2+0 = **8** | 3+3+3+0 = **9** | Original setup and diagrams exist but overstate demonstrated recovery. The pin documents a local deployment and explains trade-offs. The candidate has a release gate, upgrade/rollback guidance and claim-level quality evidence. Volume reopening was exercised. Restoring an independent backup remains untested. [Guide](../README.md) · [Release record](RELEASE_READINESS.md) |
| Deployment and CI/CD /5. Entrypoint/health 1, pinned build/persistence 2, checked CI definition 1, hosted run 1 | 1+0+0+0 = **1** | 1+2+1+0 = **4** | 1+2+1+0 = **4** | Original health route responded. Both upgraded images ran locally. The candidate adds uncached build verification and a volume-recreation CI test. Hosted CI awaits approval to create a remote head and draft PR. [Workflow](../.github/workflows/ci.yml) · [Container result](evidence/independent/container.json) |
| User experience /5. Entry/progress 2, inspection/replay/approval 2, broader browser/accessibility validation 1 | 2+0+0 = **2** | 2+2+0 = **4** | 2+2+0 = **4** | The original dashboard accepts and streams a request. Chromium verified the upgraded history, graph, preview and mobile width. Other engines, keyboard-only and screen-reader operation have no acceptance evidence. [Browser test](../verification/test_system.py) |
| **Total** | **23/100** | **75/100** | **87/100** | Engineering score for a single trusted operator. Release suitability also depends on the intended use of generated answers. |

## What the tests establish

The concurrency test synchronizes with events and inspects the still-running sibling when its unrelated child starts. The retry test checks call order and persisted deadlines. The approval test compares file bytes to the upstream report. The system restart test uses a real killed process. These assertions exercise behavior. Checking that a plan contains named nodes, that headings exist, or that a coverage branch executed provides narrower evidence.

Five targeted tests failed when run against the pinned engine and passed on the candidate. They cover spontaneous handler cancellation, zero global capacity, cancelling an active tool, logging a rolled-back journal entry, and a journal failure after a tool side effect. The last case leaves one effect, a terminal failed run and an explicit unknown outcome. The event payload records attempt counts and stable failure codes. Raw exception text and model replies stay outside it. [Engine regressions](../tests/test_engine.py)

## Reproduce

From a local clone containing the reviewed commits, use separate worktrees and environments. The `upgrade/v2` revision was local when reviewed.

```bash
export BASELINE_REQUIREMENTS="$PWD/docs/evidence/independent/baseline-requirements.txt"
git worktree add --detach ../original 21aeaad
git worktree add --detach ../pinned ba4efdc
git diff --stat 21aeaad ba4efdc
git diff ba4efdc 73e523f -- orchestrator.py utils/state.py agents app.py planner.py
(cd ../original && uv venv --python 3.12 && uv pip install -r "$BASELINE_REQUIREMENTS" && .venv/bin/python -m pytest -q)
(cd ../pinned && uv run --locked -p3.12 pytest --cov --cov-branch --cov-report=json)
(cd ../pinned && uv run --locked -p3.12 python -m benchmarks.run scheduler)
uv run --locked -p3.12 ruff check .
uv run --locked -p3.12 ruff format --check .
uv run --locked -p3.12 mypy
uv lock --check
node --check static/app.js
uv run --locked -p3.12 pytest --cov --cov-branch --cov-report=json --cov-fail-under=85
uv run --locked -p3.13 pytest -q
uv run --locked -p3.14 pytest -q
uv run --locked -p3.12 --group browser playwright install --only-shell chromium
uv run --locked -p3.12 --group browser pytest verification -q
uv run --locked -p3.12 python -m benchmarks.load
uv run --locked -p3.12 python -m benchmarks.run scheduler
```

The original requirements lack a transitive lock. The actual original test run used the previously resolved isolated installation, with versions independently inspected. The upgraded runs used fresh locked environments. For the regression comparison, run the candidate's engine test file with the pinned checkout first on `PYTHONPATH`, `--import-mode=importlib`, and the five test names in the verification record. [Machine-readable evidence](evidence/independent/verification.json)

**Hiring judgment.** The repository demonstrates hands-on async Python, state-machine design, crash recovery, and the ability to test failure boundaries. It is credible interview material for those skills. The evidence does not establish a principal-level track record running a distributed service or shipping a reliable autonomous analyst. An interview should probe the candidate's own decisions about uncertain side effects and how they would validate a grader independently of the model and fixture author.
