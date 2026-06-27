"""
app.py — FastAPI application entry point.
"""

from __future__ import annotations

import asyncio

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from orchestrator import Orchestrator
from planner import Planner
from streamer import event_stream
from utils.logger import get_logger
from utils.state import ExecutionState

log = get_logger(__name__)

app = FastAPI(
    title="Agentic AI System",
    description="Production-grade agentic pipeline",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store the latest execution state
latest_state: ExecutionState | None = None


class RunRequest(BaseModel):
    query: str


@app.get("/")
async def index():

    with open("index.html", encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.get("/health")
async def health():

    return {"status": "ok"}


@app.get("/result")
async def result():

    global latest_state

    if latest_state is None:

        return {
            "result": "No execution yet."
        }

    if not latest_state.tasks:

        return {
            "result": "No tasks executed."
        }

    report = ""

    validation = ""

    for task in latest_state.tasks:

        if task.type.name == "WRITE":

            report = task.result or ""

        elif task.type.name == "VALIDATE":

            validation = task.result or ""

    final = report

    if validation:

        final += "\n\n---------------------------------\n\n"

        final += validation

    return {
        "result": final
    }
    


@app.post("/run")
async def run(request: RunRequest):

    if not request.query.strip():

        raise HTTPException(400, "Query cannot be empty.")

    global latest_state

    state = ExecutionState()

    latest_state = state

    await state.emit("🧠 Planning task...")

    planner = Planner()

    tasks = await planner.plan(request.query)

    state.tasks = tasks

    await state.emit(f"📝 Planner created {len(tasks)} task(s).")

    orchestrator = Orchestrator(state)

    asyncio.create_task(orchestrator.run())

    return StreamingResponse(
        event_stream(state),
        media_type="text/event-stream",
    )
