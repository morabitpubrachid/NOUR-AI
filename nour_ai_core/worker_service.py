"""Lifecycle wrapper for one long-running persistent queue worker."""
from __future__ import annotations

import threading
from typing import Any

from .worker import Worker


class WorkerService:
    """Owns a worker thread and exposes deterministic start/stop/status methods."""

    def __init__(self, worker: Worker):
        self.worker = worker
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._started_at: float | None = None

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            # Worker.stop() is one-way; a stopped Worker instance is not restarted.
            if self.worker._stop.is_set():
                raise RuntimeError("a stopped worker cannot be restarted; create a new WorkerService")
            self._thread = threading.Thread(
                target=self.worker.run_forever,
                name=f"nour-worker-{self.worker.worker_id}",
                daemon=True,
            )
            self._thread.start()
            import time
            self._started_at = time.time()
            return True

    def stop(self, timeout: float = 10.0) -> bool:
        with self._lock:
            thread = self._thread
            if thread is None:
                return True
            self.worker.stop()
        thread.join(timeout=max(0.0, timeout))
        return not thread.is_alive()

    def status(self) -> dict[str, Any]:
        with self._lock:
            thread = self._thread
            return {
                "running": bool(thread and thread.is_alive()),
                "worker_id": self.worker.worker_id,
                "started_at": self._started_at,
            }
