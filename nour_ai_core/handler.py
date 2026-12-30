"""Bridge a deterministic planner callback into the persistent Worker API.

The callback is deliberately injected: model/provider selection stays outside
the execution engine, and generated prose is never interpreted as shell code.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Mapping, Sequence

from .runtime import PlanExecutor, PlanStep
from .task_store import TaskRecord


PlanProvider = Callable[[TaskRecord, Mapping[str, Any]], Sequence[PlanStep]]


class PlanTaskHandler:
    """Worker-compatible handler that plans/reconstructs and executes a task."""

    def __init__(self, executor: PlanExecutor, plan_provider: PlanProvider):
        self.executor = executor
        self.plan_provider = plan_provider

    def __call__(
        self,
        task: TaskRecord,
        checkpoint: dict[str, Any],
        save_checkpoint: Callable[[dict[str, Any]], None],
    ) -> str:
        steps = self.plan_provider(task, checkpoint)
        if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
            raise TypeError("plan_provider must return a sequence of PlanStep objects")
        if any(not isinstance(step, PlanStep) for step in steps):
            raise TypeError("plan_provider returned a non-PlanStep item")
        final_checkpoint = self.executor.execute(steps, checkpoint, save_checkpoint)
        return json.dumps(
            {
                "task_id": task.task_id,
                "completed_steps": final_checkpoint.get("completed_steps", []),
                "last_verified_step": final_checkpoint.get("last_verified_step"),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
