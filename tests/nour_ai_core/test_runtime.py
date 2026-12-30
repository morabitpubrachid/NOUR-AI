import pytest

from nour_ai_core.adapters import (
    ActionObservation, AdapterCapabilities, GuardedDispatcher,
)
from nour_ai_core.runtime import PlanExecutor, PlanStep, PlanValidationError, StepVerificationError


class FakeAdapter:
    @property
    def capabilities(self):
        return AdapterCapabilities(
            adapter_id="fake", platform="test",
            actions=frozenset({"read_screen", "browser_click"}),
            permission_state={
                "action:read_screen": True,
                "action:browser_click": True,
            },
            connected=True,
        )

    def observe(self):
        return {"ok": True}

    def execute(self, request):
        return ActionObservation("fake", request.action, True, "verified response", {"value": 7})


def test_plan_executor_checkpoints_each_verified_step():
    executor = PlanExecutor(GuardedDispatcher(
        {"fake": FakeAdapter()},
        approval_validator=lambda token, adapter_id, action, args: token == "approved",
    ))
    steps = [
        PlanStep("inspect", "fake", "read_screen", {}),
        PlanStep("click", "fake", "browser_click", {"selector": "button"}, "approved"),
    ]
    checkpoints = []
    result = executor.execute(steps, {}, checkpoints.append)
    assert result["completed_steps"] == ["inspect", "click"]
    assert len(checkpoints) == 2
    assert result["last_verified_step"] == "click"


def test_plan_executor_resumes_without_repeating_completed_steps():
    executor = PlanExecutor(GuardedDispatcher({"fake": FakeAdapter()}))
    steps = [PlanStep("inspect", "fake", "read_screen", {})]
    result = executor.execute(
        steps, {"completed_steps": ["inspect"], "step_results": {"inspect": {"success": True}}},
        lambda checkpoint: pytest.fail("completed step should not be repeated"),
    )
    assert result["completed_steps"] == ["inspect"]


def test_plan_executor_rejects_duplicate_step_ids():
    executor = PlanExecutor(GuardedDispatcher({"fake": FakeAdapter()}))
    steps = [
        PlanStep("same", "fake", "read_screen", {}),
        PlanStep("same", "fake", "read_screen", {}),
    ]
    with pytest.raises(PlanValidationError):
        executor.execute(steps, {}, lambda checkpoint: None)


def test_plan_executor_stops_when_verifier_rejects():
    executor = PlanExecutor(
        GuardedDispatcher({"fake": FakeAdapter()}),
        verifier=lambda step, payload: False,
    )
    with pytest.raises(StepVerificationError):
        executor.execute(
            [PlanStep("inspect", "fake", "read_screen", {})], {}, lambda checkpoint: None
        )
