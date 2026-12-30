"""Checkpointed plan executor over guarded device adapters.

The runtime accepts a structured plan from a trusted planner. It never turns
free-form model text into executable code or shell commands. Each step is
dispatched through GuardedDispatcher and checkpointed after verification.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from .adapters import ActionRequest, GuardedDispatcher


class PlanValidationError(ValueError):
    pass


class StepVerificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class PlanStep:
    step_id: str
    adapter_id: str
    action: str
    arguments: Mapping[str, Any]
    approval_token: str | None = None
    expected: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class StepResult:
    step_id: str
    adapter_id: str
    action: str
    success: bool
    summary: str
    data: Mapping[str, Any]


Verifier = Callable[[PlanStep, Mapping[str, Any]], bool]


class PlanExecutor:
    def __init__(
        self,
        dispatcher: GuardedDispatcher,
        *,
        verifier: Verifier | None = None,
        max_steps: int = 100,
    ):
        if not 1 <= max_steps <= 500:
            raise ValueError("max_steps must be between 1 and 500")
        self.dispatcher = dispatcher
        self.verifier = verifier or self._default_verify
        self.max_steps = max_steps

    @staticmethod
    def _default_verify(step: PlanStep, data: Mapping[str, Any]) -> bool:
        # A successful adapter response is the minimum postcondition. Plans
        # needing stronger semantics must provide a domain-specific verifier.
        return bool(data.get("success", True))

    def execute(
        self,
        steps: Sequence[PlanStep],
        checkpoint: Mapping[str, Any],
        save_checkpoint: Callable[[dict[str, Any]], None],
    ) -> dict[str, Any]:
        if len(steps) > self.max_steps:
            raise PlanValidationError(f"plan exceeds {self.max_steps} steps")
        identifiers = [step.step_id for step in steps]
        if any(not value or len(value) > 100 for value in identifiers):
            raise PlanValidationError("every step needs a non-empty id of at most 100 characters")
        if len(set(identifiers)) != len(identifiers):
            raise PlanValidationError("step ids must be unique")

        saved = dict(checkpoint)
        completed = list(saved.get("completed_steps", []))
        results = dict(saved.get("step_results", {}))
        unknown = set(completed) - set(identifiers)
        if unknown:
            raise PlanValidationError("checkpoint contains steps not present in this plan")

        for step in steps:
            if step.step_id in completed:
                continue
            observation = self.dispatcher.dispatch(
                step.adapter_id,
                ActionRequest(step.action, step.arguments, step.approval_token),
            )
            payload = {
                "success": observation.success,
                "summary": observation.summary,
                "data": dict(observation.data),
            }
            if not observation.success or not self.verifier(step, payload):
                raise StepVerificationError(f"step {step.step_id} did not satisfy its postcondition")
            results[step.step_id] = payload
            completed.append(step.step_id)
            saved = {
                "completed_steps": completed,
                "step_results": results,
                "last_verified_step": step.step_id,
            }
            save_checkpoint(saved)
        return saved
