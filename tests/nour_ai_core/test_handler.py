import json

from nour_ai_core.adapters import ActionObservation, AdapterCapabilities, GuardedDispatcher
from nour_ai_core.handler import PlanTaskHandler
from nour_ai_core.runtime import PlanExecutor, PlanStep
from nour_ai_core.task_store import TaskStore
from nour_ai_core.worker import Worker


class FakeAdapter:
    @property
    def capabilities(self):
        return AdapterCapabilities(
            "fake", "test", frozenset({"read_screen"}),
            {"action:read_screen": True}, True,
        )

    def observe(self):
        return {"ready": True}

    def execute(self, request):
        return ActionObservation("fake", request.action, True, "ok", {"ready": True})


def test_plan_task_handler_runs_inside_persistent_worker(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.enqueue("inspect test screen")
    executor = PlanExecutor(GuardedDispatcher({"fake": FakeAdapter()}))
    handler = PlanTaskHandler(
        executor,
        lambda record, checkpoint: [PlanStep("inspect", "fake", "read_screen", {})],
    )
    assert Worker(store, handler, worker_id="worker").run_once()
    finished = store.get(task.task_id)
    assert finished.status == "done"
    payload = json.loads(finished.result)
    assert payload["completed_steps"] == ["inspect"]
    assert finished.checkpoint["last_verified_step"] == "inspect"
