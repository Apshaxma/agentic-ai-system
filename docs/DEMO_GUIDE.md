# Five-minute operator demonstration

Use a fresh local data directory and the bundled synthetic report example. Install dependencies and Chromium before the timed demo. Once installed, the mock workflow needs no provider credentials or network access. On a machine with uv and Python 3.12:

```bash
uv sync --locked --all-groups --python 3.12
uv run --locked --group browser playwright install --only-shell chromium
ENGINE_PROVIDER=mock ENGINE_MOCK_DELAY=2 ENGINE_DATA_DIR="$(mktemp -d)" \
  uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Keep another terminal at the repository root for the two tests below. The delay makes overlap visible and changes the latency displayed in this demo.

| Clock | Operator action and evidence to point out |
|---|---|
| 0:00–0:50 | Select **Report generation** (report workflow), then **Run example**. Explain how the trusted planner turns two supplied notes into six nodes. Trace both source nodes into Analyze, then Write, Validate and Save. Validation also reads source records directly. |
| 0:50–1:30 | Show both source tasks running. If they have already finished, select earlier trace rows. The second task starts before the first finishes. Point to recorded attempts and elapsed time in the inspector. |
| 1:30–2:15 | Inspect the proposed report at the export gate. Read a quotation and its source ID. Show the waiting state, then **Approve export**. The exporter writes a local file only after authorization. |
| 2:15–3:00 | Select **Write report** and inspect its output and latency. Use **Play history** and **Latest**. Explain that SSE readers replay committed SQLite rows in cursor order. Mock execution consumes zero model tokens. |
| 3:00–4:15 | In the second terminal run the two named tests below. The first exercises transient failure and slot release during backoff. The second starts an isolated server, kills it after a committed attempt, restarts it and asserts the first resumed event is an interruption and the final run succeeds on a second source attempt. The dashboard remains available throughout. |
| 4:15–5:00 | Open the evaluation table. The native model finished 10/10 workflows but supplied only 2/10 complete answers. Invite the reviewer to identify a missing source line as well as checking the displayed quotations. |

```bash
uv run --locked --group browser pytest -q \
  tests/test_engine.py::test_retry_backoff_releases_slot_and_records_deadline \
  verification/test_system.py::test_abrupt_process_restart_keeps_event_cursor_and_recovers_durable_attempt
```

## Captured from the candidate

Both images come from a Chromium session against the real loopback application at `58f9198`, with the synthetic report fixture, a three-second mock delay and a disposable SQLite directory. The browser observed both source nodes running before the first capture and the approval preview before the second.

![Report workflow with both independent source reviews running](../screenshots/report-concurrency.png)

![Export waiting for the operator with the report preview visible](../screenshots/report-approval.png)

[Architecture](architecture.md) · [Model evaluation](EVALUATION_REPORT.md)
