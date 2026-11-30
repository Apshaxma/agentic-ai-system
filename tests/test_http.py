import asyncio
import json
from contextlib import asynccontextmanager

import httpx
import pytest

from app import MAX_BODY, create_app
from config import Settings
from streamer import event_stream


@asynccontextmanager
async def client_for(directory, **settings):
    app = create_app(Settings(data_dir=directory, mock_delay=0, **settings))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1",
        ) as client,
    ):
        yield client, app.state.engine.store


async def wait_status(client, run_id, status):
    async with asyncio.timeout(4):
        while True:
            state = (await client.get(f"/api/runs/{run_id}")).json()
            if state["status"] == status:
                return state
            await asyncio.sleep(0.01)


def sse_events(response):
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ") and line != "data: {}"
    ]


async def test_research_sse_replay_cross_run_isolation_and_legacy_entrypoints(tmp_path):
    async with client_for(tmp_path) as (client, _store):
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/api/info")).json() == {"provider": "mock"}
        response = await client.get("/")
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert "cdn" not in response.text
        assert (await client.get("/static/app.js")).is_success
        assert set((await client.get("/api/examples")).json()) == {"research", "document", "report"}

        response = await client.post("/run", json={"example": True})
        first = response.headers["x-run-id"]
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = sse_events(response)
        assert events[0]["kind"] == "run_created"
        assert events[-1]["status"] == "succeeded"
        assert any(event["detail"].get("handler") == "retrieve" for event in events)
        path = f"/api/runs/{first}/events"
        a, b, tail = await asyncio.gather(
            client.get(path),
            client.get(path),
            client.get(path, headers={"Last-Event-ID": str(events[3]["id"])}),
        )
        assert sse_events(a) == sse_events(b) == events
        assert sse_events(tail) == events[4:]
        assert sse_events(await client.get(path, params={"after": events[-1]["id"]})) == []
        assert "event: end" in tail.text
        assert (await client.get(path, headers={"Last-Event-ID": "-1"})).status_code == 422

        response = await client.post(
            "/api/runs",
            json={
                "workflow": "document",
                "query": "Summarize this incident",
                "document": "Distinct source",
            },
        )
        assert response.status_code == 202
        second = response.json()["id"]
        await wait_status(client, second, "succeeded")
        first_result = (await client.get("/result", params={"run_id": first})).json()["result"]
        second_result = (await client.get("/result", params={"run_id": second})).json()["result"]
        assert "offshore wind" in first_result
        assert "Distinct source" in second_result and "Distinct source" not in first_result
        assert len((await client.get("/api/runs")).json()) == 2

    async with client_for(tmp_path) as (client, _store):
        replay = await client.get(path)
        assert sse_events(replay) == events


@pytest.mark.parametrize("decision", ["approved", "denied"])
async def test_report_approval_controls_exact_export_and_is_single_use(tmp_path, decision):
    async with client_for(tmp_path) as (client, _store):
        response = await client.post("/api/runs", json={"workflow": "report", "example": True})
        run_id = response.json()["id"]
        state = await wait_status(client, run_id, "waiting_approval")
        assert state["tasks"]["export"]["attempts"] == 0
        assert "exact upstream report" in state["tool_actions"]["export"]
        assert not list(tmp_path.glob("artifacts/*.txt"))
        approval_url = f"/api/runs/{run_id}/tasks/export/approval"
        assert (await client.post(approval_url, json={"decision": "other"})).status_code == 422
        assert (await client.post(approval_url, json={"decision": decision})).status_code == 200
        assert (await client.post(approval_url, json={"decision": decision})).status_code == 409
        if decision == "approved":
            final = await wait_status(client, run_id, "succeeded")
            [file] = list(tmp_path.glob("artifacts/*.txt"))
            assert file.read_text() == final["tasks"]["write"]["output"]["text"]
        else:
            final = await wait_status(client, run_id, "failed")
            assert final["tasks"]["export"]["error"] == "approval_denied"
            assert not list(tmp_path.glob("artifacts/*.txt"))


async def test_request_boundaries_and_unknown_ids(tmp_path):
    async with client_for(tmp_path, max_live_runs=1) as (client, _store):
        endpoint = "/api/runs"
        assert (await client.post(endpoint, json={"query": "   "})).status_code == 400
        assert (await client.post(endpoint, json={"query": 12})).status_code == 422
        assert (await client.post(endpoint, json={"query": "a", "tasks": []})).status_code == 422
        assert (
            await client.post(endpoint, json={"query": "a", "workflow": "document"})
        ).status_code == 400
        assert (
            await client.post(endpoint, json={"example": True, "document": "a"})
        ).status_code == 400
        assert (
            await client.post(
                endpoint, json={"query": "one"}, headers={"Origin": "http://evil.test"}
            )
        ).status_code == 403
        assert (
            await client.post(endpoint, json={"query": "one"}, headers={"Origin": "http://["})
        ).status_code == 403
        assert (
            await client.post(
                endpoint, json={"query": "one"}, headers={"Sec-Fetch-Site": "cross-site"}
            )
        ).status_code == 403
        assert (await client.post(endpoint, content="hello")).status_code == 415

        async def oversized():
            yield b'{"query":"'
            yield b"a" * MAX_BODY

        assert (
            await client.post(
                endpoint, content=oversized(), headers={"Content-Type": "application/json"}
            )
        ).status_code == 413
        assert (await client.get(endpoint, headers={"Host": "untrusted.test"})).status_code == 400
        missing = "dedcdeaa-5f78-4af6-bd94-ecb7c75d7278"
        assert (await client.get(f"{endpoint}/{missing}")).status_code == 404
        assert (await client.get(f"{endpoint}/{missing}/events")).status_code == 404
        assert (await client.get(f"{endpoint}/invalid")).status_code == 422

        response = await client.post(
            endpoint,
            json={"example": True, "workflow": "report"},
            headers={"Origin": "http://127.0.0.1"},
        )
        run_id = response.json()["id"]
        await wait_status(client, run_id, "waiting_approval")
        assert (await client.post(endpoint, json={"example": True})).status_code == 429
        assert (
            await client.post(
                f"{endpoint}/{run_id}/tasks/missing/approval", json={"decision": "approved"}
            )
        ).status_code == 404
        assert (await client.post(f"{endpoint}/{run_id}/cancel", json={})).status_code == 200
        await wait_status(client, run_id, "cancelled")
        assert (await client.post(f"{endpoint}/{run_id}/cancel", json={})).status_code == 409


async def test_sse_heartbeat_has_no_cursor_and_disconnect_does_not_drain_journal(tmp_path):
    async with client_for(tmp_path) as (client, store):
        run_id = (
            await client.post("/api/runs", json={"workflow": "report", "example": True})
        ).json()["id"]
        await wait_status(client, run_id, "waiting_approval")
        original = store.events(run_id, 0)
        async with asyncio.timeout(2):
            frames = event_stream(store, run_id, original[-1].id, heartbeat=0.005, poll=0.002)
            assert await anext(frames) == "retry: 1000\n\n"
            assert await anext(frames) == ": keep-alive\n\n"
            await frames.aclose()
        assert store.events(run_id, 0) == original


async def test_stream_admission_precedes_legacy_submission_and_releases_slot(tmp_path):
    async with client_for(tmp_path, max_event_streams=1) as (client, store):
        ident = (
            await client.post("/api/runs", json={"example": True, "workflow": "report"})
        ).json()["id"]
        await wait_status(client, ident, "waiting_approval")
        path = f"/api/runs/{ident}/events"
        reader = asyncio.create_task(client.get(path))
        async with asyncio.timeout(3):
            while (await client.get(path + "?after=-1")).status_code != 429:
                await asyncio.sleep(0.002)
        assert (await client.post("/run", json={"example": True})).status_code == 429
        assert len(store.recent()) == 1
        reader.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reader
        approvals = await asyncio.gather(
            *(
                client.post(
                    f"/api/runs/{ident}/tasks/export/approval", json={"decision": "approved"}
                )
                for _ in range(4)
            )
        )
        assert sorted(r.status_code for r in approvals) == [200, 409, 409, 409]
        await wait_status(client, ident, "succeeded")
        assert (
            sum(
                e.kind == "attempt_started" and e.task_id == "export"
                for e in store.events(ident, 0)
            )
            == 1
        )
        assert (await client.get(path)).status_code == 200


async def test_cross_scheme_origin_and_unvalidated_result(tmp_path):
    async with client_for(tmp_path) as (client, store):
        assert (
            await client.post(
                "/api/runs", json={"example": True}, headers={"Origin": "https://127.0.0.1"}
            )
        ).status_code == 403
        rid = (await client.post("/api/runs", json={"example": True})).json()["id"]
        assert (await client.get("/result", params={"run_id": rid})).json() == {"result": ""}
        await wait_status(client, rid, "succeeded")
        assert (
            "[source-1:" in (await client.get("/result", params={"run_id": rid})).json()["result"]
        )
