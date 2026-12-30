"""SQLite-backed task queue with leases, checkpoints, retries and audit events.

The store is safe to share between local worker threads/processes using SQLite's
transaction locking. A lease makes abandoned work claimable after a worker exits.
Handlers must still make device actions idempotent before retrying them.
"""
from __future__ import annotations

import json
import random
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    goal: str
    status: str
    attempt: int
    max_attempts: int
    checkpoint: dict[str, Any]
    result: str | None
    error: str | None
    lease_owner: str | None
    lease_until: float | None
    available_at: float


class TaskStore:
    """Persistent task state. Create one instance per process/database path."""

    def __init__(self, database: str | Path, *, retry_base_seconds: float = 2.0, retry_max_seconds: float = 300.0):
        if retry_base_seconds < 0 or retry_max_seconds < retry_base_seconds:
            raise ValueError("invalid retry delay bounds")
        self.retry_base_seconds = retry_base_seconds
        self.retry_max_seconds = retry_max_seconds
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN
                        ('queued','running','waiting_approval','paused','done','failed','cancelled')),
                    attempt INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    checkpoint TEXT NOT NULL DEFAULT '{}',
                    result TEXT,
                    error TEXT,
                    lease_owner TEXT,
                    lease_until REAL,
                    available_at REAL NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS tasks_claim_idx
                    ON tasks(status, lease_until, created_at);
                CREATE TABLE IF NOT EXISTS task_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
                    event_key TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    UNIQUE(task_id, event_key)
                );
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
            if "available_at" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN available_at REAL NOT NULL DEFAULT 0")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        return db

    @staticmethod
    def _record(row: sqlite3.Row | None) -> TaskRecord | None:
        if row is None:
            return None
        return TaskRecord(
            task_id=row["task_id"], goal=row["goal"], status=row["status"],
            attempt=row["attempt"], max_attempts=row["max_attempts"],
            checkpoint=json.loads(row["checkpoint"]), result=row["result"],
            error=row["error"], lease_owner=row["lease_owner"],
            lease_until=row["lease_until"], available_at=row["available_at"],
        )

    def enqueue(self, goal: str, *, task_id: str | None = None, max_attempts: int = 5) -> TaskRecord:
        goal = goal.strip()
        if not goal:
            raise ValueError("goal must not be empty")
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        now, identifier = time.time(), task_id or str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT INTO tasks(task_id,goal,status,max_attempts,created_at,updated_at) "
                "VALUES(?,?,'queued',?,?,?)",
                (identifier, goal, max_attempts, now, now),
            )
            self._event(db, identifier, "created", "created", {"goal": goal})
            return self.get(identifier, db=db)  # type: ignore[return-value]

    def get(self, task_id: str, *, db: sqlite3.Connection | None = None) -> TaskRecord | None:
        if db is not None:
            return self._record(db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone())
        with self._connect() as connection:
            return self.get(task_id, db=connection)

    def list(self, *, statuses: tuple[str, ...] | None = None, limit: int = 100) -> list[TaskRecord]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._connect() as db:
            if statuses:
                marks = ",".join("?" for _ in statuses)
                rows = db.execute(
                    f"SELECT * FROM tasks WHERE status IN ({marks}) ORDER BY created_at LIMIT ?",
                    (*statuses, limit),
                ).fetchall()
            else:
                rows = db.execute("SELECT * FROM tasks ORDER BY created_at LIMIT ?", (limit,)).fetchall()
            return [self._record(row) for row in rows]  # type: ignore[misc]

    def claim(self, worker_id: str, *, lease_seconds: int = 60) -> TaskRecord | None:
        if not worker_id.strip() or not 5 <= lease_seconds <= 3600:
            raise ValueError("worker_id is required and lease_seconds must be 5..3600")
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT * FROM tasks
                   WHERE attempt < max_attempts AND
                     ((status='queued' AND available_at <= ?) OR (status='running' AND lease_until < ?))
                   ORDER BY created_at LIMIT 1""", (now, now),
            ).fetchone()
            if row is None:
                db.commit()
                return None
            attempt = row["attempt"] + 1
            db.execute(
                "UPDATE tasks SET status='running',attempt=?,lease_owner=?,lease_until=?,"
                "error=NULL,updated_at=? WHERE task_id=?",
                (attempt, worker_id, now + lease_seconds, now, row["task_id"]),
            )
            self._event(db, row["task_id"], f"claimed:{attempt}", "claimed",
                        {"worker_id": worker_id, "attempt": attempt})
            claimed = db.execute("SELECT * FROM tasks WHERE task_id=?", (row["task_id"],)).fetchone()
            db.commit()
            return self._record(claimed)

    def heartbeat(self, task_id: str, worker_id: str, *, lease_seconds: int = 60) -> bool:
        now = time.time()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE tasks SET lease_until=?,updated_at=? WHERE task_id=? AND status='running' AND lease_owner=?",
                (now + lease_seconds, now, task_id, worker_id),
            )
            return cursor.rowcount == 1

    def save_checkpoint(self, task_id: str, worker_id: str, checkpoint: dict[str, Any]) -> bool:
        encoded = json.dumps(checkpoint, ensure_ascii=False, separators=(",", ":"))
        now = time.time()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE tasks SET checkpoint=?,updated_at=? WHERE task_id=? AND status='running' AND lease_owner=?",
                (encoded, now, task_id, worker_id),
            )
            return cursor.rowcount == 1

    def add_event(self, task_id: str, event_key: str, kind: str, payload: dict[str, Any]) -> bool:
        with self._connect() as db:
            return self._event(db, task_id, event_key, kind, payload)

    @staticmethod
    def _event(db: sqlite3.Connection, task_id: str, event_key: str,
               kind: str, payload: dict[str, Any]) -> bool:
        cursor = db.execute(
            "INSERT OR IGNORE INTO task_events(task_id,event_key,kind,payload,created_at) VALUES(?,?,?,?,?)",
            (task_id, event_key, kind, json.dumps(payload, ensure_ascii=False), time.time()),
        )
        return cursor.rowcount == 1

    def events(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT event_key,kind,payload,created_at FROM task_events WHERE task_id=? ORDER BY event_id",
                (task_id,),
            ).fetchall()
            return [{"event_key": r["event_key"], "kind": r["kind"],
                     "payload": json.loads(r["payload"]), "created_at": r["created_at"]} for r in rows]

    def finish(self, task_id: str, worker_id: str, result: str) -> bool:
        return self._terminal(task_id, worker_id, "done", result=result)

    def fail(self, task_id: str, worker_id: str, error: str, *, retryable: bool = True) -> str | None:
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None or row["status"] != "running" or row["lease_owner"] != worker_id:
                db.rollback()
                return None
            status = "queued" if retryable and row["attempt"] < row["max_attempts"] else "failed"
            if status == "queued":
                raw_delay = self.retry_base_seconds * (2 ** max(0, row["attempt"] - 1))
                delay = min(self.retry_max_seconds, raw_delay) * random.uniform(0.8, 1.2)
            else:
                delay = 0.0
            db.execute(
                "UPDATE tasks SET status=?,error=?,available_at=?,lease_owner=NULL,lease_until=NULL,updated_at=? WHERE task_id=?",
                (status, error[:4000], now + delay, now, task_id),
            )
            self._event(db, task_id, f"failure:{row['attempt']}", "failure",
                        {"error": error[:1000], "will_retry": status == "queued"})
            db.commit()
            return status

    def _terminal(self, task_id: str, worker_id: str, status: str,
                  *, result: str | None = None) -> bool:
        now = time.time()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE tasks SET status=?,result=?,error=NULL,lease_owner=NULL,lease_until=NULL,updated_at=? "
                "WHERE task_id=? AND status='running' AND lease_owner=?",
                (status, result, now, task_id, worker_id),
            )
            if cursor.rowcount:
                self._event(db, task_id, f"{status}:{uuid.uuid4()}", status, {"result": result})
            return cursor.rowcount == 1

    def pause(self, task_id: str) -> bool:
        return self._change_status(task_id, ("queued", "running", "waiting_approval"), "paused")

    def resume(self, task_id: str) -> bool:
        return self._change_status(task_id, ("paused",), "queued")

    def cancel(self, task_id: str) -> bool:
        return self._change_status(task_id, ("queued", "running", "waiting_approval", "paused"), "cancelled")

    def _change_status(self, task_id: str, allowed: tuple[str, ...], target: str) -> bool:
        marks = ",".join("?" for _ in allowed)
        now = time.time()
        with self._connect() as db:
            cursor = db.execute(
                f"UPDATE tasks SET status=?,lease_owner=NULL,lease_until=NULL,updated_at=? "
                f"WHERE task_id=? AND status IN ({marks})",
                (target, now, task_id, *allowed),
            )
            if cursor.rowcount:
                self._event(db, task_id, f"status:{target}:{uuid.uuid4()}", target, {})
            return cursor.rowcount == 1
