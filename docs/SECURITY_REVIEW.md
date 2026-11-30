# Security review

**Use on a trusted, single-operator machine bound to loopback.** Any process that can reach the API can read the complete run history, cancel work, or approve export. The service has no identity, session or per-user permission model. A run UUID identifies a record. Host and Origin validation protect browser-facing boundaries. Neither establishes caller identity.

| Boundary | Verified behavior | Residual exposure |
|---|---|---|
| HTTP and admission | Host allowlist, strict same-scheme and authority for browser Origin, cross-site write checks, JSON-only mutations, a 96 KiB request limit before parsing and schema bounds. A live SSE reader occupies a permit until disconnection. The default limit is 32. Rejected legacy streaming submissions leave no orphan run. | Non-browser local clients can omit Origin. Readers, request bodies and network connections consume system resources. Use the documented host bind or loopback port publication. |
| Approval and effects | A trusted tool declaration gates export. Preview and execution use the first successful parent's persisted text, a generated run ID and a validated task ID. Concurrent decisions produced one acceptance, three conflicts and one export attempt. An accepted decision cannot be re-applied to an already settled task. | The person or process making a decision shares local authority. Trusted extensions execute with process rights. A crash or cancellation cannot reverse an external effect. |
| Interrupted effects | A running approved tool fails with an unknown outcome on recovery. Explicit cancellation and a failed success-checkpoint write now preserve uncertainty even when the effect already happened. The restart tests count actual handler invocations. | The artifact rename and SQLite commit are separate durability boundaries. Host power failure, arbitrary external tools and directory-fsync guarantees were outside the test. |
| Retrieved text and model authority | Inputs are represented as numbered, bounded quotations. Output is validated against allowed source IDs and roles. The report renderer takes text from the original record. The model has no tool schema and cannot submit a graph or grant approval. The browser renders untrusted data literally. | Semantic manipulation remains possible. A held-out attributed instruction was presented as a finding. Source verification cannot establish the truth of a supplied document or that its advice applies. |
| Stored and outbound data | SQLite and artifacts use a private data directory by default. A client with `trust_env=False` sends the query and bounded source lines to the configured endpoint. Remote endpoints require HTTPS. API credentials are excluded from runtime fingerprints and events. The final container runs as UID 10001. | History and outputs are plaintext. Existing directory permissions, backups, disk space and provider data handling are operator responsibilities. A model alias can change behind the same name. |
| Dependencies and logs | State changes and sanitized journal entries share a transaction. Transition logs now follow commit. Locked runtime and development/browser package scans returned no known vulnerabilities. Redacted Gitleaks history scanning reported no matches. | Advisory results are time-dependent. Secret scans do not prove absence. A Python package scan does not cover system packages, the browser binary or the model runtime. |

[HTTP boundary tests](../tests/test_http.py) · [State and approval tests](../tests/test_engine.py) · [System tests](../verification/test_system.py) · [Held-out outputs](evidence/independent/ollama-heldout.json)

## Authentication and deployment assumptions

The engine and file lock require a single owner and a local filesystem. Use a dedicated data directory and one Uvicorn worker. The container listens on all interfaces internally so Docker can forward its port. The host publication in the instructions is explicitly `127.0.0.1`. Port publication on an external interface or a shared reverse proxy changes the trust boundary. The API's lack of per-user authorization would then expose the full operator capability set. Browser tests exercise same-origin requests and safe rendering. A general adversarial assessment of an exposed service was outside this review.

Cancellation stops cooperative work. Python extensions can block the loop or perform their own I/O. A provider can continue processing an already transmitted request after local cancellation. For a tool with an uncertain result, inspect the run-specific artifact before requesting a new operation. The direct HTTP submission endpoint treats separate POSTs as separate runs. A retry with a lost response can create a second workflow requiring its own approval.

## Supply-chain evidence

The original resolved environment had 18 advisory rows across pytest, python-dotenv and Starlette, nine distinct advisory IDs. Route applicability is separate from package version exposure. The candidate's runtime and all-groups locked Python dependency sets returned zero known findings. The runtime inventory records 20 installed distributions with their declared licenses and installed notice paths. The container also carries Debian components and the Python interpreter. See the [inventory](evidence/independent/runtime-licenses.json), [audit records](evidence/independent/verification.json) and [rights-holder options](RELEASE_READINESS.md).

```bash
uv export --locked --no-dev --no-emit-project -q -o /tmp/agentic-runtime.txt
uv export --locked --all-groups --no-emit-project -q -o /tmp/agentic-all.txt
uv run --locked pip-audit --strict --require-hashes --disable-pip -r /tmp/agentic-runtime.txt
uv run --locked pip-audit --strict --require-hashes --disable-pip -r /tmp/agentic-all.txt
gitleaks git --redact --no-banner --log-opts=--all .
uv run --locked pytest tests/test_http.py tests/test_providers.py tests/test_engine.py -q
```
