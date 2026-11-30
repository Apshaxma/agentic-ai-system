# Security

## Operating boundary

This is a single-operator local app. Bind to `127.0.0.1` on the host. Anyone with access to the local service can read the full run history, approve tools, or cancel work. Run on a trusted workstation or inside an isolated local environment. Remote multi-user operation would require authentication, authorization, admission limits, and per-user data isolation.

State, documents and exported reports are plaintext. Use a private local volume and a data directory protected by OS permissions. Keep the engine offline with the mock provider when working with data that cannot leave the machine. A remote provider receives the query, task instruction and bounded source quotations. Remote endpoints require HTTPS. The provider endpoint is operator configuration. Protect `.env` and avoid placing credentials in prompts or source files.

The application accepts reviewed workflow templates over HTTP. Models cannot choose tools or generate task specifications. Report export requires an explicit local decision and uses engine-generated path components. Report text remains untrusted and is shown literally in the browser. Application logs contain stable IDs and error codes. Keep host checks, JSON-only mutations, body limits and output schemas enabled.

Use trusted Python extensions only. They execute with process privileges. Approval and cancellation are orchestration controls. They cannot roll back an external action. Audit local artifacts after an uncertain interruption.

## Reporting

See the [independent security review](docs/SECURITY_REVIEW.md) for the tested boundary and residual risks.

Use GitHub private vulnerability reporting if the repository has it enabled. Otherwise ask the maintainer for a private contact route before sending sensitive details. Include the affected revision, scope, and the minimum information needed to triage. Omit customer data and secrets.
