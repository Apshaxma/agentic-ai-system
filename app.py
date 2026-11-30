"""Local FastAPI transport for the framework-independent orchestration engine."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import StringConstraints
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agents import registries
from agents.providers import HTTPProvider, MockProvider, Provider, runtime_key
from config import Settings
from orchestrator import CapacityError, Orchestrator
from planner import EXAMPLES, Planner, WorkflowName
from streamer import event_stream
from task import Schema, Text
from utils.state import Store

ROOT = Path(__file__).resolve().parent
MAX_BODY = 96 * 1024
MAX_CURSOR = 2**63 - 1


class RunRequest(Schema):
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    workflow: WorkflowName = "research"
    document: Text | None = None
    example: bool = False


class Decision(Schema):
    decision: Literal["approved", "denied"]


class LocalRequestBoundary:
    """Enforce same-origin writes and bound JSON bodies before request parsing."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        try:
            parsed = urlsplit(origin) if origin else None
        except ValueError:
            parsed = None
        if (
            origin
            and (
                parsed is None
                or parsed.scheme != scope["scheme"]
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.netloc != headers.get("host")
            )
        ) or headers.get("sec-fetch-site") == "cross-site":
            await JSONResponse({"detail": "Cross-origin writes are disabled"}, 403)(
                scope, receive, send
            )
            return
        if headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            await JSONResponse({"detail": "Expected application/json"}, 415)(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_BODY:
                await JSONResponse({"detail": "Request body is too large"}, 413)(
                    scope, receive, send
                )
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        pending = True

        async def replay() -> Message:
            nonlocal pending
            if pending:
                pending = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def engine(request: Request) -> Orchestrator:
    value: Orchestrator = request.app.state.engine
    return value


def create_app(
    settings: Settings | None = None, *, provider_override: Provider | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(instance: FastAPI) -> AsyncIterator[None]:
        cfg = settings or Settings()
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60, connect=4), trust_env=False
        ) as client:
            provider = provider_override or (
                MockProvider(cfg.mock_delay)
                if cfg.provider == "mock"
                else HTTPProvider(cfg, client)
            )
            agents, tools = registries(provider, cfg.data_dir)
            store = Store(cfg.data_dir)
            manager = Orchestrator(
                store,
                agents,
                tools,
                concurrency=cfg.concurrency,
                max_live_runs=cfg.max_live_runs,
                runtime_key=runtime_key(cfg),
            )
            instance.state.event_streams = 0
            instance.state.engine = manager
            instance.state.settings = cfg
            try:
                manager.recover()
                yield
            finally:
                try:
                    await manager.close()
                finally:
                    store.close()

    instance = FastAPI(title="Agentic AI System", version="2.0.0", lifespan=lifespan)
    instance.add_middleware(LocalRequestBoundary)
    instance.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    instance.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @instance.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Request does not match the expected schema"}, 422)

    @instance.exception_handler(KeyError)
    async def missing(request: Request, error: KeyError) -> JSONResponse:
        return JSONResponse({"detail": "Run or task not found"}, 404)

    @instance.get("/")
    async def index() -> FileResponse:
        return FileResponse(
            ROOT / "index.html",
            headers={
                "Content-Security-Policy": (
                    "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
                ),
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @instance.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @instance.get("/api/info")
    async def info(request: Request) -> dict[str, str]:
        cfg: Settings = request.app.state.settings
        return {"provider": cfg.provider}

    @instance.get("/api/examples")
    async def examples() -> object:
        return {name: {"query": item.query} for name, item in EXAMPLES.items()}

    @instance.get("/api/runs")
    async def history(request: Request) -> object:
        return engine(request).store.recent()

    def submit(request: Request, body: RunRequest) -> str:
        cfg: Settings = request.app.state.settings
        try:
            if not body.query and not body.example:
                raise ValueError("Enter a query or load an example")
            if body.example and body.document is not None:
                raise ValueError("Choose an example or supply your own document")
            workflow = Planner().plan(
                body.query, body.workflow, body.document, example=body.example
            )
            return engine(request).submit(workflow, cfg.policy(), cfg.per_run_concurrency).id
        except CapacityError as exc:
            raise HTTPException(429, "Too many live runs. Finish or cancel a run first.") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @instance.post("/api/runs", status_code=202)
    async def create_run(request: Request, body: RunRequest) -> dict[str, str]:
        return {"id": submit(request, body)}

    @instance.get("/api/runs/{run_id}")
    async def checkpoint(request: Request, run_id: UUID) -> object:
        manager = engine(request)
        run = manager.store.run(str(run_id))
        tasks = manager.store.tasks(str(run_id))
        actions = {
            spec.id: manager.tools.get(spec.handler).action
            for spec in run.workflow.tasks
            if spec.kind == "tool"
        }
        return {
            "id": run.id,
            "workflow": run.workflow,
            "status": run.status,
            "tasks": tasks,
            "tool_actions": actions,
            "recovery_blocked": not run.status.terminal and run.runtime_key != manager.runtime_key,
        }

    def stream(request: Request, run_id: str, after: int) -> StreamingResponse:
        store = engine(request).store
        store.run(run_id)
        return StreamingResponse(
            event_stream(store, run_id, after),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
                "X-Run-ID": run_id,
                "X-Content-Type-Options": "nosniff",
            },
        )

    async def stream_slot(request: Request) -> AsyncIterator[None]:
        state = request.app.state
        if state.event_streams >= state.settings.max_event_streams:
            raise HTTPException(429, "Too many active event streams")
        state.event_streams += 1
        try:
            yield
        finally:
            state.event_streams -= 1

    @instance.get("/api/runs/{run_id}/events", dependencies=[Depends(stream_slot)])
    async def events(
        request: Request,
        run_id: UUID,
        after: Annotated[int, Query(ge=0, le=MAX_CURSOR)] = 0,
        last_event_id: Annotated[int | None, Header(ge=0, le=MAX_CURSOR)] = None,
    ) -> StreamingResponse:
        return stream(request, str(run_id), after if last_event_id is None else last_event_id)

    @instance.post("/api/runs/{run_id}/tasks/{task_id}/approval")
    async def approval(
        request: Request, run_id: UUID, task_id: str, body: Decision
    ) -> dict[str, str]:
        try:
            engine(request).decide(str(run_id), task_id, body.decision)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"decision": body.decision}

    @instance.post("/api/runs/{run_id}/cancel")
    async def cancel(request: Request, run_id: UUID) -> dict[str, str]:
        try:
            engine(request).cancel(str(run_id))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"status": "cancelled"}

    @instance.post("/run", dependencies=[Depends(stream_slot)])
    async def run_stream(request: Request, body: RunRequest) -> StreamingResponse:
        return stream(request, submit(request, body), 0)

    @instance.get("/result")
    async def result(request: Request, run_id: UUID) -> dict[str, str]:
        store = engine(request).store
        store.run(str(run_id))
        tasks = store.tasks(str(run_id))
        if tasks["validate"].output is None:
            return {"result": ""}
        outputs = [tasks[node].output for node in ("write", "validate")]
        return {"result": "\n\n".join(output.text for output in outputs if output is not None)}

    return instance


app = create_app()
