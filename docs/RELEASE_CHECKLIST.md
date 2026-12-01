# Release checklist

**Disposition on November 30, 2026.** Ready for a supervised local portfolio demonstration. Public distribution and deployment remain on hold.

| Gate | Evidence and disposition |
|---|---|
| Candidate identity | `codex/independent-release-audit` at `58f9198ce4da23824950b0771869c9833703d2fa`. The local portfolio branch adds documentation and synthetic screenshots. |
| Regression matrix | Closeout rerun passed 63 tests each on CPython 3.12, 3.13 and 3.14. The 3.12 suite reported 97.69% combined branch-aware coverage. Both Chromium/process tests passed with the installed Playwright browser. |
| Static checks | Ruff lint and format checks passed. Strict mypy passed across 19 source files. |
| Security checks | Strict pip-audit against hashed locked runtime requirements reported no known vulnerabilities. Gitleaks reported zero findings across seven candidate-history commits and the local documentation directory. Hosted GitGuardian passed on the reviewed PR. Passing scanners do not establish ownership or confidentiality clearance. |
| Hosted CI | Existing [draft PR #1](https://github.com/Apshaxma/agentic-ai-system/pull/1) is open against main at the candidate SHA. The Python 3.12, 3.13 and 3.14 quality jobs and the container recreation job succeeded. GitGuardian was a separate successful check. [Actions run](https://github.com/Apshaxma/agentic-ai-system/actions/runs/46404201939) |
| Research preservation | `codex/model-quality` remains at `c544685b757ac29e29c3698be57706af5d82ddb2`. The documented decision rejects the verifier. [Results](EXPERIMENTAL_LEARNINGS.md) |
| Operator scope | One trusted operator, one worker, loopback access, local filesystem and plaintext checkpoints. Human review must cover missing evidence and source-role errors. Hosted model compatibility remains unverified. [Security review](SECURITY_REVIEW.md) |
| Rights holder decision | The repository LICENSE records license status without granting a reuse license. Owner must confirm authority over contributions and assets, review bundled dependency and image notices, and decide whether to retain the notice or grant a license. No choice has been made on the owner's behalf. [Notice](../LICENSE) · [Options and inventories](RELEASE_READINESS.md) |
| Publication gate | Owner review and approval are required before pushing the portfolio supplement, merging, publishing or deploying. The candidate CI record applies to the reviewed PR head. |

For a local rerun, use the [verification commands](../README.md#verification). Reproduce the runtime scan with the same hashed inputs as CI:

```bash
uv export --locked --no-dev --no-emit-project --quiet -o /tmp/engine-runtime.txt
uv run --locked pip-audit --strict --require-hashes --disable-pip -r /tmp/engine-runtime.txt
```
