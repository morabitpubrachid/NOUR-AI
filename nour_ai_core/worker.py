"""Resumable worker loop for the NOUR AI persistent task queue.

A handler receives the saved checkpoint and must checkpoint only verified,
serializable progress. The worker never interprets arbitrary model output as
a command; concrete tool execution belongs in a separately reviewed adapter.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Protocol

from .task_store import TaskRecord, TaskStore


class NonRetryableTaskError(Exception):
    """Raised when retrying the same task cannot safely succeed."""


class TaskHandler(Protocol):
    def __call__(
        self,
        task: TaskRecord,
        checkpoint: dict[str, Any],
        save_checkpoint: Callable[[dict[str, Any]], None],
    ) -> str: ...


class Worker:
    def __init__(
        self,
        store: TaskStore,
        handler: TaskHandler,
        *,
        worker_id: str,
        lease_seconds: int = 30,
        idle_sleep: float = 1.0,
        max_idle_sleep: float = 10.0,
    ):
        if not worker_id.strip():
            raise ValueError("worker_id is required")
        if not 5 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be 5..3600")
        self.store, self.handler, self.worker_id = store, handler, worker_id
        self.lease_seconds = lease_seconds
        self.idle_sleep, self.max_idle_sleep = idle_sleep, max_idle_sleep
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run_once(self) -> bool:
        task = self.store.claim(self.worker_id, lease_seconds=self.lease_seconds)
        if task is None:
            return False

        lost_lease = threading.Event()
        heartbeat_stop = threading.Event()

        def heartbeat() -> None:
            interval = max(1.0, self.lease_seconds / 3)
            while not heartbeat_stop.wait(interval):
                if not self.store.heartbeat(task.task_id, self.worker_id,
                                            lease_seconds=self.lease_seconds):
                    lost_lease.set()
                    return

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()

        def save(checkpoint: dict[str, Any]) -> None:
            if lost_lease.is_set() or not self.store.save_checkpoint(
                task.task_id, self.worker_id, checkpoint
            ):
                lost_lease.set()
                raise RuntimeError("worker lease was lost; refusing stale checkpoint")

        try:
            result = self.handler(task, task.checkpoint, save)
            if lost_lease.is_set():
                return True
            self.store.finish(task.task_id, self.worker_id, str(result))
        except Exception as error:
            if not lost_lease.is_set():
                self.store.fail(
                    task.task_id, self.worker_id,
                    f"{type(error).__name__}: {error}",
                    retryable=not isinstance(error, NonRetryableTaskError),
                )
        finally:
            heartbeat_stop.set()
            thread.join(timeout=2)
        return True

    def run_forever(self) -> None:
        delay = self.idle_sleep
        while not self._stop.is_set():
            if self.run_once():
                delay = self.idle_sleep
                continue
            self._stop.wait(delay)
            delay = min(self.max_idle_sleep, max(self.idle_sleep, delay * 1.5))
