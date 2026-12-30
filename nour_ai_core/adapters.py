"""Common contracts and guarded dispatch for NOUR AI device adapters.

Concrete Windows, Android and browser implementations live in separate modules.
This layer makes capabilities and permission state explicit and checks policy at
the final dispatch boundary. It intentionally performs no OS interaction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

from .policy import ActionPolicy, Decision


@dataclass(frozen=True)
class AdapterCapabilities:
    adapter_id: str
    platform: str
    actions: frozenset[str]
    permission_state: Mapping[str, bool] = field(default_factory=dict)
    connected: bool = False


@dataclass(frozen=True)
class ActionRequest:
    action: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    approval_token: str | None = None


@dataclass(frozen=True)
class ActionObservation:
    adapter_id: str
    action: str
    success: bool
    summary: str
    data: Mapping[str, Any] = field(default_factory=dict)
    requires_user_attention: bool = False


@runtime_checkable
class DeviceAdapter(Protocol):
    @property
    def capabilities(self) -> AdapterCapabilities: ...

    def observe(self) -> Mapping[str, Any]:
        """Return a fresh, read-only observation of the connected device."""

    def execute(self, request: ActionRequest) -> ActionObservation:
        """Execute one previously authorized action and report its outcome."""


class AdapterUnavailable(RuntimeError):
    pass


class ActionNotAuthorized(PermissionError):
    pass


class GuardedDispatcher:
    """Dispatch only actions supported by a connected, permissioned adapter."""

    def __init__(
        self,
        adapters: Mapping[str, DeviceAdapter],
        policy: ActionPolicy | None = None,
        *,
        approval_validator: Callable[[str, str, str, Mapping[str, Any]], bool] | None = None,
    ):
        self._adapters = dict(adapters)
        self._policy = policy or ActionPolicy()
        self._approval_validator = approval_validator

    def capabilities(self) -> dict[str, AdapterCapabilities]:
        return {key: adapter.capabilities for key, adapter in self._adapters.items()}

    def dispatch(self, adapter_id: str, request: ActionRequest) -> ActionObservation:
        adapter = self._adapters.get(adapter_id)
        if adapter is None:
            raise AdapterUnavailable(f"Adapter is not registered: {adapter_id}")
        caps = adapter.capabilities
        if not caps.connected:
            raise AdapterUnavailable(f"Adapter is not connected: {adapter_id}")
        if request.action not in caps.actions:
            raise AdapterUnavailable(f"Action is not supported by {adapter_id}: {request.action}")
        required_permission = f"action:{request.action}"
        if not caps.permission_state.get(required_permission, False):
            raise AdapterUnavailable(f"Required permission is not granted: {required_permission}")

        approved = False
        if request.approval_token and self._approval_validator is not None:
            approved = bool(self._approval_validator(
                request.approval_token, adapter_id, request.action, request.arguments
            ))
        decision = self._policy.evaluate(
            request.action, request.arguments, user_approved=approved
        )
        if decision.decision is Decision.DENY:
            raise ActionNotAuthorized(decision.reason)
        if decision.decision is Decision.REQUIRE_APPROVAL:
            raise ActionNotAuthorized(decision.reason)

        result = adapter.execute(request)
        if result.adapter_id != adapter_id or result.action != request.action:
            raise RuntimeError("Adapter returned an observation for a different action")
        return result
