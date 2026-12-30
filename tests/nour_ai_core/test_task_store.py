import time

from nour_ai_core import TaskStore


def test_task_survives_store_reopen_and_worker_lease_expires(tmp_path):
    database = tmp_path / "state" / "tasks.sqlite3"
    first = TaskStore(database)
    created = first.enqueue("Prepare a report", task_id="task-1", max_attempts=3)
    assert created.status == "queued"

    claimed = first.claim("worker-a", lease_seconds=5)
    assert claimed and claimed.attempt == 1
    assert first.save_checkpoint("task-1", "worker-a", {"phase": "research", "done": ["source-a"]})

    reopened = TaskStore(database)
    saved = reopened.get("task-1")
    assert saved and saved.checkpoint["phase"] == "research"
    assert reopened.claim("worker-b") is None

    # Simulate a crashed worker without waiting five seconds.
    with reopened._connect() as db:
        db.execute("UPDATE tasks SET lease_until=? WHERE task_id=?", (time.time() - 1, "task-1"))
    recovered = reopened.claim("worker-b")
    assert recovered and recovered.attempt == 2
    assert recovered.checkpoint["done"] == ["source-a"]


def test_retry_budget_and_terminal_failure(tmp_path):
    store = TaskStore(tmp_path / "tasks.db", retry_base_seconds=0)
    store.enqueue("do work", task_id="retry-me", max_attempts=2)
    task = store.claim("worker")
    assert task
    assert store.fail(task.task_id, "worker", "temporary") == "queued"
    task = store.claim("worker")
    assert task and task.attempt == 2
    assert store.fail(task.task_id, "worker", "still broken") == "failed"
    assert store.get("retry-me").status == "failed"


def test_events_are_idempotent_and_finish_requires_lease_owner(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    store.enqueue("do work", task_id="events")
    task = store.claim("worker-a")
    assert task
    assert store.add_event("events", "step-1", "step_started", {"step": 1})
    assert not store.add_event("events", "step-1", "step_started", {"step": 1})
    assert not store.finish("events", "worker-b", "wrong worker")
    assert store.finish("events", "worker-a", "verified")
    assert store.get("events").result == "verified"
    assert [event["kind"] for event in store.events("events")][-1] == "done"


def test_pause_resume_cancel_transitions(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    store.enqueue("pause me", task_id="pause")
    assert store.pause("pause")
    assert store.claim("worker") is None
    assert store.resume("pause")
    assert store.claim("worker")
    assert store.cancel("pause")
    assert store.get("pause").status == "cancelled"
