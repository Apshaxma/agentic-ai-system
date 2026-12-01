# Local HTTP and fault reference

Start the [offline server](../README.md#quick-start). The interactive schema is at [local Swagger UI](http://127.0.0.1:8000/docs), with OpenAPI JSON at `/openapi.json`. A single local operator owns every run on this instance.

| Method and path | Request | Successful response |
|---|---|---|
| GET / | None | HTML dashboard |
| GET /health | None | JSON object with status ok |
| GET /api/info | None | Object with the configured provider |
| GET /api/examples | None | Workflow names mapped to objects containing a query |
| GET /api/runs | None | Recent summaries with id, status, created_at and workflow |
| POST /api/runs | Run request below | 202, object with id (UUID) |
| GET /api/runs/{id} | UUID path | id, workflow graph, run status, task checkpoints keyed by ID, tool_actions and recovery_blocked |
| GET /api/runs/{id}/events | Optional nonnegative after query or Last-Event-ID header | text/event-stream with committed events after the cursor |
| POST /api/runs/{id}/tasks/{task}/approval | JSON decision of approved or denied | Object echoing decision |
| POST /api/runs/{id}/cancel | JSON content type, send {} | Object with status cancelled |
| POST /run | Same run request | SSE stream, X-Run-ID response header |
| GET /result | Required run_id UUID query | Object with result text, empty before validation output is available |

A run request accepts `workflow` (research by default, document or report), `query` (up to 2,000 characters), optional nonempty `document` (up to 12,000 characters) and boolean `example` (default false). Supply a question or select an example. Example mode loads both question and source text. Custom document analysis requires a document. Extra fields fail validation. [HTTP implementation](../app.py) · [Task schemas](../task.py)

## Start, inspect and replay

Run the following in Bash with the server running. After a report reaches its approval gate, replace approved with denied to exercise rejection on a fresh run. A repeated decision receives 409.

```bash
base=http://127.0.0.1:8000
id=$(curl -fsS "$base/api/runs" -H 'Content-Type: application/json' \
  -d '{"workflow":"report","example":true}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
# Wait until the export enters its approval gate (up to 30 seconds).
for i in {1..30}; do
  state=$(curl -fsS "$base/api/runs/$id" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  [ "$state" = waiting_approval ] && break
  sleep 1
done
curl -fsS "$base/api/runs/$id/tasks/export/approval" -H 'Content-Type: application/json' \
  -d '{"decision":"approved"}'
curl -N "$base/api/runs/$id/events" -H 'Last-Event-ID: 1'
curl -fsS "$base/result?run_id=$id"
```

A recorded opening frame from an isolated run:

```text
id: 1
event: update
data: {"id":1,"at":1796119894.3195162,"kind":"run_created","task_id":null,"status":"queued","detail":{}}
```

The stream starts with a retry interval. A reconnect uses the last committed numeric ID, which takes precedence over the after query. Heartbeats carry no ID. Terminal streams drain the journal before sending an end event. [Streamer](../streamer.py)

**Errors.** Invalid workflow combinations return 400, disallowed cross-origin writes 403, missing runs or tasks 404, stale decisions or invalid cancellation 409, oversized bodies 413, incorrect write content type 415, invalid schema or cursor 422 and capacity exhaustion 429. API error details are short messages. The host middleware can separately reject an invalid host. [HTTP tests](../tests/test_http.py)

## Exercise failure behavior without a live provider

```bash
uv run --locked pytest -q tests/test_engine.py::test_retry_backoff_releases_slot_and_records_deadline
uv run --locked pytest -q tests/test_engine.py::test_timeout_exhaustion_skips_descendants_and_isolates_sibling
uv run --locked pytest -q tests/test_http.py::test_report_approval_controls_exact_export_and_is_single_use
uv run --locked --group browser pytest -q verification/test_system.py::test_abrupt_process_restart_keeps_event_cursor_and_recovers_durable_attempt
```

The retry test injects a transient failure and checks the stored retry deadline. Timeout exhaustion skips dependent work while the independent sibling can finish. The approval test covers both choices and replays the decision. The process test restarts a disposable server and checks the replay suffix and durable attempt count. The recovery screenshot was taken using the same kill-after-start boundary.

## Reproduce the release evaluation

```bash
uv run --locked python -m benchmarks.run quality
uv run --locked python -m benchmarks.evidence_quality --split heldout --provider mock
uv run --locked python -m benchmarks.evidence_quality --split heldout --provider ollama --model qwen2.5:0.5b --endpoint http://127.0.0.1:11434
```

The last command needs a running Ollama service with that model. Hardware and model versions affect timing and answers. The 30-case comparison used a separate frozen research harness on the preserved experimental branch. [Research protocol and evidence locations](EXPERIMENTAL_LEARNINGS.md)
