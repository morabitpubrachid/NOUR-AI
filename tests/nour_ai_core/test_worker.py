import threading
import time

from nour_ai_core import TaskStore
from nour_ai_core.worker import NonRetryableTaskError, Worker


def test_worker_checkpoints_then_finishes(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.enqueue("do staged work")
    observed = []

    def handler(record, checkpoint, save):
        observed.append(checkpoint)
        save({"phase": "verified", "completed": ["step-1"]})
        return "all done"

    worker = Worker(store, handler, worker_id="worker-1")
    assert worker.run_once()
    saved = store.get(task.task_id)
    assert saved.status == "done"
    assert saved.result == "all done"
    assert observed == [{}]
    assert saved.checkpoint["completed"] == ["step-1"]


def test_worker_retry_resumes_from_saved_checkpoint(tmp_path):
    store = TaskStore(tmp_path / "tasks.db", retry_base_seconds=0)
    task = store.enqueue("retry work", max_attempts=3)
    attempts = []

    def flaky(record, checkpoint, save):
        attempts.append(checkpoint.copy())
        if not checkpoint:
            save({"phase": "downloaded", "items": ["a"]})
            raise RuntimeError("temporary network failure")
        assert checkpoint["items"] == ["a"]
        return "resumed and finished"

    worker = Worker(store, flaky, worker_id="worker-1")
    assert worker.run_once()
    assert store.get(task.task_id).status == "queued"
    assert worker.run_once()
    final = store.get(task.task_id)
    assert final.status == "done"
    assert final.result == "resumed and finished"
    assert attempts == [{}, {"phase": "downloaded", "items": ["a"]}]


def test_worker_stop_does_not_claim_new_tasks(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    store.enqueue("first")
    store.enqueue("second")
    worker = Worker(store, lambda task, cp, save: "ok",
                    worker_id="worker-1", idle_sleep=0.01)
    worker.run_once()
    worker.stop()
    worker.run_forever()
    assert [x.status for x in store.list()] == ["done", "queued"]


def test_non_retryable_worker_error_fails_without_requeue(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.enqueue("unsafe to retry", max_attempts=5)

    def handler(record, checkpoint, save):
        raise NonRetryableTaskError("permission denied")

    assert Worker(store, handler, worker_id="worker-1").run_once()
    failed = store.get(task.task_id)
    assert failed.status == "failed"
    assert failed.attempt == 1
