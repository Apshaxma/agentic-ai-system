# Release readiness

**Approve local, supervised evaluation of the engine. Hold a public release and any unattended report or recommendation workflow.** The review candidate earns 87/100 for the original engineering categories. The held-out model completed 2/10 tasks despite 10/10 successful engine runs. The permission gate provides a useful place for human inspection, but approval alone cannot establish report quality. [Audit and scoring](INDEPENDENT_AUDIT.md) · [Evaluation](EVALUATION_REPORT.md)

| Release gate | Observed status on November 30, 2026 |
|---|---|
| Local implementation and test matrix | 63 tests passed on each of Python 3.12.15, 3.13.16 and 3.14.4. Both Chromium/process tests passed. Ruff, formatting, strict mypy, lock validation and JavaScript syntax passed. |
| Coverage | 964/980 statements and 218/230 branches. Combined coverage on 3.12 was 97.69%, branches alone 94.78%. This run includes configuration in the measured source set. |
| Concurrent execution | Six saturated waves admitted 96 runs, each with four roots and a join. All 480 tasks ran exactly once. Peak active attempts reached four with a per-run limit of three. Six excess runs were rejected. All runners and wake signals retired. SQLite integrity check returned `ok`. |
| Crash, faults and approvals | A killed server recovered an ordinary attempt, exhausted budgets stopped retries, saved retry deadlines held, and a replayed cursor returned the expected suffix. Simulated journal failures rolled back transitions and events. A started tool whose success could not be recorded was classified uncertain. Four concurrent approval requests produced one decision and one attempted export. |
| Container | No-cache BuildKit build succeeded using locked packages and digest-pinned Python and uv sources. The runtime contains the repository notice. The uv build tool is mounted during installation. Running as UID 10001, the image completed a streamed run. A new container on the same named volume returned the same checkpoint and all 13 committed events. [Smoke result](evidence/independent/container.json) |
| Quality and hosted interoperability | Native Ollama recovered the incident evidence. Other new inputs still failed relevance and completeness. The loopback compatible service accepted requests but produced poor classifications. Hosted model compatibility remains unmeasured. Hosted CI passed for the reviewed PR head. [Run](https://github.com/Apshaxma/agentic-ai-system/actions/runs/46404201939) |
| Rights and publication | No repository license grant has been selected. Draft PR #1 is open. Publication and deployment remain on hold. |

## Deployment and CI review

Use the README's loopback host bind, an operator-owned private local directory or named volume, and one worker. Stop the process before copying the complete data directory, including SQLite sidecars and artifacts. Finish or cancel pending work before changing the engine contract. The new binary reads earlier completed results and event history. A pending prior-version run parks safely. For rollback, start the matching older revision against the stopped backup. Reopening a named volume was tested. The separate backup/restore procedure is documented and unexercised. [Run instructions](../README.md) · [Legacy-DB observation](evidence/independent/legacy-checkpoint.json)

The builder installs dependencies from `uv.lock` and pins both base image references by digest. The build context uses an allowlist. An uncached build still needs access to package files and base image layers. Build attestations, timestamps, hardware architecture and builder version can vary. These tests establish functional recreation for this platform.

```bash
docker build --no-cache -t agentic-audit:local .
python3 verification/container_smoke.py agentic-audit:local
actionlint .github/workflows/ci.yml
```

The PR workflow uses a read-only contents token, pinned action SHAs, disabled credential persistence, a three-version Python matrix and a separate container job. The 3.12 job audits locked runtime dependencies and runs Chromium tests. Jobs now have 20-minute timeouts and explicit Bash semantics. The container job verifies recreation on a private disposable volume. The unfiltered `pull_request` trigger accepts an opened draft PR. GitHub repository settings, fork approval and runner availability can affect execution. All four Actions jobs passed on the draft PR. [Workflow](../.github/workflows/ci.yml) · [GitHub event reference](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)

The upstream advertised `main` at `21aeaad` as its sole branch. The prepared draft targets `main` from local `codex/independent-release-audit`. That comparison includes the original upgrade commits. Reviewers can also compare `ba4efdc..HEAD` to isolate this audit's implementation and evidence. Opening a draft against `upgrade/v2` would require publishing an additional remote base branch. The preparation used the existing remote base.

## Licensing decision for the rights holder

The original tree had no repository license. The pinned `LICENSE` records that status. Public visibility permits viewing and GitHub forking under GitHub's terms. It does not supply a general redistribution grant. Confirm authority over earlier contributions, screenshots and other assets before making a grant. [Current notice](../LICENSE) · [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

| Rights-holder option | Consequence for recipients |
|---|---|
| Retain the existing notice | Continue private or individually authorized use. Downstream users need permission for uses beyond applicable law and platform terms. |
| MIT | Broad reuse, modification and proprietary redistribution are permitted with preservation of the copyright and permission notice. [MIT text](https://opensource.org/license/mit) |
| Apache-2.0 | Permissive redistribution includes an express contributor patent grant with termination provisions. Recipients preserve required notices and identify modifications. [Apache text](https://www.apache.org/licenses/LICENSE-2.0) |
| MPL-2.0 | File-level copyleft requires availability of covered source when distributing covered executables. Separate files in a larger work can carry different terms. [MPL text](https://www.mozilla.org/en-US/MPL/2.0/) |

The Linux runtime has 20 Python distributions. Their installed metadata identifies MIT, BSD-3-Clause, Apache-2.0, MPL-2.0 and PSF-2.0 terms. Examples include Apache-2.0 for opentelemetry-api and MPL-2.0 for certifi. Preserve the bundled notices and review source-availability requirements before redistributing the image. The image has 105 Debian package records in addition to the Python runtime. Python metadata alone cannot clear the base image or its native libraries. The model ran in a separate Ollama container and its weights are absent from the application image. The verification environment had 59 Python distributions. Playwright declares Apache-2.0, and pytest, mypy and Ruff declare MIT. The downloaded Qwen2.5 0.5B model displayed Apache License 2.0 through Ollama. The browser binary and other model variants require their own review. [Verification environment inventory](evidence/independent/verification-environment-licenses.json). [Installed license and notice inventory](evidence/independent/runtime-licenses.json) · [Mozilla distribution guidance](https://www.mozilla.org/en-US/MPL/2.0/FAQ/)

## Decisions outstanding

1. **Remote review.** [Draft PR #1](https://github.com/Apshaxma/agentic-ai-system/pull/1) remains open against `main`. The local portfolio supplement awaits owner review.
2. **Intended release.** The selected scope is a supervised, single-operator local prototype. An unattended analyst needs a model and an independently reviewed evaluation corpus that meet an owner-defined acceptance threshold. The present held-out results do not justify that use.
3. **Distribution.** A rights holder chooses whether to grant a license and clears relevant third-party distribution obligations. Hosted-provider support requires a designated model, authorized endpoint and usage budget if it is to be part of the release claim.
