import pytest

from nour_ai_core.adapters import ActionNotAuthorized, ActionRequest, GuardedDispatcher
from nour_ai_core.desktop import PyAutoGUIDesktopAdapter


class FakeImage:
    size = (800, 600)

    def save(self, stream, format):
        stream.write(b"fake-png")


class FakeDesktop:
    FAILSAFE = True
    PAUSE = 0

    def __init__(self):
        self.calls = []

    def screenshot(self):
        return FakeImage()

    def size(self):
        return (800, 600)

    def click(self, **kwargs):
        self.calls.append(("click", kwargs))

    def moveTo(self, x, y):
        self.calls.append(("move", x, y))

    def write(self, text):
        self.calls.append(("write", text))

    def press(self, key):
        self.calls.append(("press", key))

    def scroll(self, amount):
        self.calls.append(("scroll", amount))


def test_desktop_observation_returns_screenshot_metadata():
    adapter = PyAutoGUIDesktopAdapter(backend=FakeDesktop())
    snapshot = adapter.observe()
    assert snapshot["screen_width"] == 800
    assert snapshot["screen_height"] == 600
    assert snapshot["image_png_base64"]


def test_desktop_click_requires_approval_at_dispatch_boundary():
    adapter = PyAutoGUIDesktopAdapter(backend=FakeDesktop())
    dispatcher = GuardedDispatcher({"desktop": adapter})
    with pytest.raises(ActionNotAuthorized):
        dispatcher.dispatch("desktop", ActionRequest("mouse_click", {"x": 20, "y": 30}))
    assert adapter.backend.calls == []


def test_approved_desktop_click_is_executed():
    adapter = PyAutoGUIDesktopAdapter(backend=FakeDesktop())
    dispatcher = GuardedDispatcher(
        {"desktop": adapter},
        approval_validator=lambda token, adapter_id, action, args: token == "approved",
    )
    result = dispatcher.dispatch(
        "desktop",
        ActionRequest("mouse_click", {"x": 20, "y": 30}, approval_token="approved"),
    )
    assert result.success
    assert adapter.backend.calls == [("click", {"x": 20, "y": 30, "clicks": 1})]


def test_desktop_coordinates_and_text_are_validated():
    adapter = PyAutoGUIDesktopAdapter(backend=FakeDesktop())
    with pytest.raises(ValueError):
        adapter.execute(ActionRequest("mouse_click", {"x": 900, "y": 20}))
    with pytest.raises(ValueError):
        adapter.execute(ActionRequest("type_text", {"text": "x" * 4001}))
