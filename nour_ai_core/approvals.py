"""Durable, scoped, single-use approvals for consequential NOUR AI actions.

Only a hash of the bearer token is persisted. Tokens are bound to a task,
adapter, action and canonical argument digest, and are consumed atomically.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any, Mapping


def _arguments_digest(arguments: Mapping[str, Any]) -> str:
    payload = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ApprovalStore:
    """SQLite-backed approval records. A token can authorize exactly one matching action."""

    def __init__(self, database: str | Path):
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS action_approvals (
                    token_hash TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    arguments_hash TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    consumed_at REAL,
                    created_at REAL NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS approvals_expiry_idx ON action_approvals(expires_at)")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        return db

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def issue(
        self,
        *,
        task_id: str,
        adapter_id: str,
        action: str,
        arguments: Mapping[str, Any],
        ttl_seconds: int = 300,
    ) -> str:
        if not all(value.strip() for value in (task_id, adapter_id, action)):
            raise ValueError("task_id, adapter_id and action are required")
        if not 1 <= ttl_seconds <= 3600:
            raise ValueError("ttl_seconds must be between 1 and 3600")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._connect() as db:
            db.execute(
                """INSERT INTO action_approvals
                   (token_hash,task_id,adapter_id,action,arguments_hash,expires_at,created_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (self._token_hash(token), task_id, adapter_id, action,
                 _arguments_digest(arguments), now + ttl_seconds, now),
            )
        return token

    def validate_and_consume(
        self,
        token: str,
        adapter_id: str,
        action: str,
        arguments: Mapping[str, Any],
        *,
        task_id: str | None = None,
    ) -> bool:
        if not token:
            return False
        now = time.time()
        digest = self._token_hash(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM action_approvals WHERE token_hash=?", (digest,)
            ).fetchone()
            valid = bool(
                row is not None
                and row["consumed_at"] is None
                and row["expires_at"] > now
                and row["adapter_id"] == adapter_id
                and row["action"] == action
                and row["arguments_hash"] == _arguments_digest(arguments)
                and (task_id is None or row["task_id"] == task_id)
            )
            if valid:
                db.execute(
                    "UPDATE action_approvals SET consumed_at=? WHERE token_hash=? AND consumed_at IS NULL",
                    (now, digest),
                )
            db.commit()
            return valid

    def revoke(self, token: str) -> bool:
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM action_approvals WHERE token_hash=? AND consumed_at IS NULL",
                (self._token_hash(token),),
            )
            return cursor.rowcount == 1

    def purge_expired(self) -> int:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM action_approvals WHERE expires_at <= ?", (time.time(),))
            return cursor.rowcount
