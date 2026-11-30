"""Real HTTP process, browser interactions, and abrupt restart verification."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright


def loopback_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def serve(tmp_path, port, *, delay="0.1"):
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "ENGINE_PROVIDER": "mock",
        "ENGINE_MOCK_DELAY": delay,
        "ENGINE_DATA_DIR": str(tmp_path / "state"),
        "ENGINE_PER_RUN_CONCURRENCY": "1",
        "ENGINE_MAX_ATTEMPTS": "3",
    }
    with (tmp_path / "server.log").open("ab") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--timeout-graceful-shutdown",
                "2",
            ],
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            with httpx.Client(base_url=base, timeout=4, trust_env=False) as client:
                for _ in range(120):
                    if process.poll() is not None:
                        break
                    try:
                        ready = client.get("/health").is_success
                    except httpx.TransportError:
                        ready = False
                    if ready:
                        yield base, process
                        return
                    time.sleep(0.05)
                raise RuntimeError((tmp_path / "server.log").read_text())
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=7)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def test_browser_approval_history_replay_and_untrusted_text(tmp_path):
    with serve(tmp_path, loopback_port()) as (base, _), sync_playwright() as browser_tool:
        browser = browser_tool.chromium.launch()
        page = browser.new_page(viewport={"width": 1370, "height": 970})
        issues = []
        page.on("pageerror", lambda error: issues.append(str(error)))
        page.goto(base)
        page.get_by_label("Workflow", exact=True).select_option("report")
        page.get_by_role("button", name="Run example").click()
        approve = page.get_by_role("button", name="Approve export")
        expect(approve).to_be_visible(timeout=15_000)
        expect(page.locator("#approval-preview")).to_contain_text("99.9% availability")
        expect(page.locator("#graph .node")).to_have_count(6)
        assert not list((tmp_path / "state").glob("artifacts/*.txt"))
        approve.click()
        expect(page.locator("#run-title")).to_contain_text("succeeded")
        assert len(list((tmp_path / "state").glob("artifacts/*.txt"))) == 1

        page.get_by_role("button", name="Write report succeeded").click()
        expect(page.locator("#task-output")).to_contain_text("Three tickets")
        run_url = page.url
        screenshot = os.environ.get("ENGINE_DEMO_SCREENSHOT")
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)

        page.get_by_role("button", name="Play history").click()
        expect(page.locator("#run-title")).to_contain_text("queued")
        page.get_by_role("button", name="Latest").click()
        expect(page.locator("#run-title")).to_contain_text("succeeded")
        page.reload()
        assert page.url == run_url
        expect(page.locator("#run-title")).to_contain_text("succeeded")

        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_label("Workflow", exact=True).select_option("document")
        page.get_by_label("Question").fill("Review the supplied note.")
        payload = '<img src=x onerror="globalThis.executed=true"> review this content'
        page.get_by_label("Source text").fill(payload)
        page.get_by_role("button", name="Run workflow").click()
        expect(page.locator("#run-title")).to_contain_text("succeeded")
        page.get_by_role("button", name="Write report succeeded").click()
        expect(page.locator("#task-output")).to_contain_text(payload)
        expect(page.locator("#task-output img")).to_have_count(0)
        assert not page.evaluate("Boolean(globalThis.executed)")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not issues
        browser.close()


def test_abrupt_process_restart_keeps_event_cursor_and_recovers_durable_attempt(tmp_path: Path):
    port = loopback_port()
    with (
        serve(tmp_path, port, delay="1.5") as (base, process),
        httpx.Client(
            base_url=base,
            timeout=6,
            trust_env=False,
        ) as client,
    ):
        run_id = client.post("/api/runs", json={"example": True}).json()["id"]
        run = f"/api/runs/{run_id}"
        with client.stream("GET", f"{run}/events") as stream:
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    event = json.loads(line.removeprefix("data: "))
                    if event.get("kind") == "attempt_started":
                        cursor = event["id"]
                        break
            else:
                raise AssertionError(
                    "Did not observe a committed attempt before killing the process"
                )
        process.kill()
        process.wait(timeout=4)

    with (
        serve(tmp_path, port) as (base, _),
        httpx.Client(base_url=base, timeout=8, trust_env=False) as client,
    ):
        response = client.get(f"{run}/events", headers={"Last-Event-ID": str(cursor)})
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ") and line != "data: {}"
        ]
        assert events[0]["id"] > cursor
        assert events[0]["kind"] == "task_interrupted"
        assert events[-1]["kind"] == "run_finished"
        assert events[-1]["status"] == "succeeded"
        assert client.get(run).json()["tasks"]["source-1"]["attempts"] == 2
