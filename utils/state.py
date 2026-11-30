"""Single-owner SQLite checkpoint store and append-only event journal."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

from filelock import FileLock
from pydantic import Field

from task import (
    TRANSITIONS,
    RetryPolicy,
    RunRecord,
    RunStatus,
    Schema,
    TaskRecord,
    TaskStatus,
    Workflow,
)
from utils.logger import logger


class Event(Schema):
    id: int
    at: float
    kind: str
    task_id: str | None
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)


class Store:
    def __init__(self, directory: Path) -> None:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = FileLock(directory / "engine.lock", timeout=0)
        self.lock.acquire()
        db: sqlite3.Connection | None = None
        try:
            path = directory / "engine.sqlite3"
            os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
            db = sqlite3.connect(path)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at REAL NOT NULL, body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS runs_recent ON runs(created_at DESC);
                CREATE INDEX IF NOT EXISTS runs_unfinished ON runs(created_at)
                    WHERE status IN ('queued', 'running', 'waiting_approval');
                CREATE TABLE IF NOT EXISTS tasks (
                    run_id TEXT REFERENCES runs(id), id TEXT NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY(run_id, id)
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, run_id TEXT REFERENCES runs(id), at REAL NOT NULL,
                    kind TEXT NOT NULL, task_id TEXT, status TEXT NOT NULL, detail TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS events_by_run ON events(run_id, id);
            """)
        except BaseException:
            if db is not None:
                db.close()
            self.lock.release()
            raise
        self.db = db
        self._pending_logs: list[dict[str, Any]] = []

    def close(self) -> None:
        try:
            self.db.close()
        finally:
            self.lock.release()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        # State methods are synchronous. Each public mutation owns one transaction.
        try:
            with self.db:
                yield
            for event in self._pending_logs:
                logger.info("%s", json.dumps(event))
        finally:
            self._pending_logs.clear()

    def create(
        self, workflow: Workflow, policy: RetryPolicy, concurrency: int, key: str
    ) -> RunRecord:
        run = RunRecord(
            id=str(uuid.uuid4()),
            workflow=workflow,
            status=RunStatus.QUEUED,
            policy=policy,
            concurrency=concurrency,
            created_at=time.time(),
            runtime_key=key,
        )
        with self._transaction():
            self.db.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?)",
                (run.id, run.status, run.created_at, run.model_dump_json()),
            )
            self.db.executemany(
                "INSERT INTO tasks VALUES (?, ?, ?)",
                (
                    (run.id, spec.id, TaskRecord(id=spec.id).model_dump_json())
                    for spec in workflow.tasks
                ),
            )
            self._event(run.id, "run_created", run.status)
        return run

    def run(self, run_id: str) -> RunRecord:
        row = self.db.execute("SELECT body FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return RunRecord.model_validate_json(row["body"])

    def recent(self, limit: int = 30) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self.db.execute(
                """
            SELECT id, status, created_at, json_extract(body, '$.workflow.name') AS workflow
            FROM runs ORDER BY created_at DESC LIMIT ?
        """,
                (limit,),
            )
        ]

    def unfinished(self) -> Iterator[str]:
        rows = self.db.execute("""
            SELECT id FROM runs WHERE status IN ('queued', 'running', 'waiting_approval')
            ORDER BY created_at
        """).fetchall()
        return (row["id"] for row in rows)

    def tasks(self, run_id: str) -> dict[str, TaskRecord]:
        return {
            row["id"]: TaskRecord.model_validate_json(row["body"])
            for row in self.db.execute("SELECT id, body FROM tasks WHERE run_id=?", (run_id,))
        }

    def set_run(self, run_id: str, status: RunStatus) -> None:
        with self._transaction():
            self._set_run(run_id, status)

    def _set_run(self, run_id: str, status: RunStatus) -> None:
        run = self.run(run_id)
        if run.status == status:
            return
        if run.status.terminal:
            raise ValueError("Run is already terminal")
        updated = run.model_copy(update={"status": status})
        self.db.execute(
            "UPDATE runs SET status=?, body=? WHERE id=?",
            (status, updated.model_dump_json(), run_id),
        )
        self._event(run_id, "run_finished" if status.terminal else "run_status", status)

    def change(
        self,
        run_id: str,
        before: TaskRecord,
        status: TaskStatus,
        kind: str,
        *,
        handler: str | None = None,
        **fields: Any,
    ) -> TaskRecord:
        with self._transaction():
            return self._change(run_id, before, status, kind, fields, handler=handler)

    def _change(
        self,
        run_id: str,
        before: TaskRecord,
        status: TaskStatus,
        kind: str,
        fields: dict[str, Any],
        *,
        handler: str | None = None,
    ) -> TaskRecord:
        if status not in TRANSITIONS.get(before.status, set()):
            raise ValueError(f"Invalid transition from {before.status} to {status}")
        updated = TaskRecord.model_validate({**before.model_dump(), **fields, "status": status})
        cursor = self.db.execute(
            "UPDATE tasks SET body=? WHERE run_id=? AND id=? AND body=?",
            (updated.model_dump_json(), run_id, before.id, before.model_dump_json()),
        )
        if cursor.rowcount != 1:
            raise ValueError("Stale task checkpoint")
        detail = {
            "handler": handler,
            "attempt": updated.attempts,
            "error": updated.error,
            "retry_at": updated.retry_at,
            "latency_ms": updated.latency_ms,
            "approval": updated.approval,
            "usage": updated.output.usage.model_dump() if updated.output else None,
        }
        self._event(run_id, kind, status, task_id=before.id, detail=detail)
        return updated

    def decide(self, run_id: str, task_id: str, decision: Literal["approved", "denied"]) -> None:
        self.run(run_id)
        task = self.tasks(run_id)[task_id]
        if task.status != TaskStatus.WAITING_APPROVAL:
            raise ValueError("Task is not waiting for approval")
        target = TaskStatus.PENDING if decision == "approved" else TaskStatus.FAILED
        self.change(
            run_id,
            task,
            target,
            "approval_decided",
            approval=decision,
            error="approval_denied" if decision == "denied" else None,
        )

    def end(self, run_id: str, status: RunStatus, reason: str) -> None:
        with self._transaction():
            tools = {spec.id for spec in self.run(run_id).workflow.tasks if spec.kind == "tool"}
            for task in self.tasks(run_id).values():
                if not task.status.terminal:
                    error = (
                        "tool_outcome_unknown"
                        if task.id in tools and task.status == TaskStatus.RUNNING
                        else reason
                    )
                    self._change(
                        run_id, task, TaskStatus.CANCELLED, "task_cancelled", {"error": error}
                    )
            self._set_run(run_id, status)

    def _event(
        self,
        run_id: str,
        kind: str,
        status: str,
        task_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.db.execute(
            "INSERT INTO events (run_id, at, kind, task_id, status, detail) VALUES (?,?,?,?,?,?)",
            (run_id, time.time(), kind, task_id, status, json.dumps(detail or {})),
        )
        self._pending_logs.append(
            {
                "run_id": run_id,
                "task_id": task_id,
                "event": kind,
                "status": status,
                **(detail or {}),
            }
        )

    def events(self, run_id: str, after: int, limit: int = 100) -> list[Event]:
        return [
            Event(
                id=row["id"],
                at=row["at"],
                kind=row["kind"],
                task_id=row["task_id"],
                status=row["status"],
                detail=json.loads(row["detail"]),
            )
            for row in self.db.execute(
                "SELECT * FROM events WHERE run_id=? AND id>? ORDER BY id LIMIT ?",
                (run_id, after, limit),
            )
        ]
