import time

from nour_ai_core.policy import ActionPolicy, Decision
from nour_ai_core.task_store import TaskStore


def test_approved_browser_press_can_run():
    assert ActionPolicy().evaluate("browser_press", user_approved=True).decision is Decision.ALLOW


def test_dead_worker_on_last_attempt_fails_the_task(tmp_path):
    store = TaskStore(tmp_path / "t.db")
    task = store.enqueue("g", max_attempts=1)
    store.claim("w", lease_seconds=5)
    with store._connect() as db:
        db.execute("UPDATE tasks SET lease_until=?", (time.time() - 1,))
    assert store.claim("w2") is None
    assert store.get(task.task_id).status == "failed"


def test_paused_last_attempt_can_resume(tmp_path):
    store = TaskStore(tmp_path / "t.db")
    task = store.enqueue("g", max_attempts=1)
    store.claim("w")
    store.pause(task.task_id)
    store.resume(task.task_id)
    assert store.claim("w").task_id == task.task_id
