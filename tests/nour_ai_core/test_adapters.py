import pytest

from nour_ai_core.adapters import (
    ActionNotAuthorized,
    ActionObservation,
    ActionRequest,
    AdapterCapabilities,
    AdapterUnavailable,
    GuardedDispatcher,
)


class FakeAdapter:
    def __init__(self, *, actions, permissions, connected=True):
        self._caps = AdapterCapabilities(
            adapter_id="fake", platform="test", actions=frozenset(actions),
            permission_state=permissions, connected=connected,
        )
        self.calls = []

    @property
    def capabilities(self):
        return self._caps

    def observe(self):
        return {"screen": "fake"}

    def execute(self, request):
        self.calls.append(request)
        return ActionObservation("fake", request.action, True, "simulated")


def test_dispatch_requires_connected_adapter_and_permission():
    adapter = FakeAdapter(actions={"read_screen"}, permissions={}, connected=False)
    dispatcher = GuardedDispatcher({"fake": adapter})
    with pytest.raises(AdapterUnavailable):
        dispatcher.dispatch("fake", ActionRequest("read_screen"))
    assert adapter.calls == []


def test_unknown_or_external_action_requires_explicit_approval():
    adapter = FakeAdapter(
        actions={"browser_click"},
        permissions={"action:browser_click": True},
    )
    dispatcher = GuardedDispatcher({"fake": adapter})
    with pytest.raises(ActionNotAuthorized):
        dispatcher.dispatch("fake", ActionRequest("browser_click", {"target": "Continue"}))
    assert adapter.calls == []


def test_approved_supported_action_is_dispatched_and_verified():
    adapter = FakeAdapter(
        actions={"browser_click"},
        permissions={"action:browser_click": True},
    )
    dispatcher = GuardedDispatcher(
        {"fake": adapter},
        approval_validator=lambda token, adapter_id, action, args: token == "test-approval" and action == "browser_click",
    )
    result = dispatcher.dispatch(
        "fake", ActionRequest("browser_click", {"target": "Continue"}, approval_token="test-approval")
    )
    assert result.success
    assert len(adapter.calls) == 1


def test_security_bypass_is_denied_even_with_approval():
    adapter = FakeAdapter(
        actions={"bypass_mfa"},
        permissions={"action:bypass_mfa": True},
    )
    dispatcher = GuardedDispatcher({"fake": adapter})
    with pytest.raises(ActionNotAuthorized):
        dispatcher.dispatch("fake", ActionRequest("bypass_mfa", approval_token="approved"))
    assert adapter.calls == []


def test_missing_adapter_fails_closed():
    with pytest.raises(AdapterUnavailable):
        GuardedDispatcher({}).dispatch("windows", ActionRequest("read_screen"))
