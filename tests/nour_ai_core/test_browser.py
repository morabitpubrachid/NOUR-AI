import pytest

from nour_ai_core.adapters import ActionNotAuthorized, ActionRequest, GuardedDispatcher
from nour_ai_core.browser import PlaywrightBrowserAdapter


class FakeLocator:
    def __init__(self):
        self.calls = []

    @property
    def first(self):
        return self

    def inner_text(self, timeout=None):
        return "Visible sample page"

    def click(self):
        self.calls.append(("click",))

    def fill(self, value):
        self.calls.append(("fill", value))

    def press(self, key):
        self.calls.append(("press", key))


class FakePage:
    url = "https://example.test/"
    def __init__(self):
        self.target = FakeLocator()
    def locator(self, selector):
        return self.target
    def title(self):
        return "Test page"
    def goto(self, url, wait_until):
        self.url = url
        return type("Response", (), {"status": 200})()
    def screenshot(self, type):
        return b"fake-image"
    def set_default_timeout(self, value):
        pass


class FakeBrowser:
    def __init__(self):
        self.page = FakePage()
    def is_connected(self):
        return True


def make_adapter():
    adapter = object.__new__(PlaywrightBrowserAdapter)
    adapter.adapter_id = "browser"
    adapter._browser = FakeBrowser()
    adapter._page = adapter._browser.page
    return adapter


def test_browser_read_observes_page():
    result = make_adapter().execute(ActionRequest("browser_read"))
    assert result.data["title"] == "Test page"


def test_browser_click_is_approval_gated():
    adapter = make_adapter()
    dispatcher = GuardedDispatcher({"browser": adapter})
    with pytest.raises(ActionNotAuthorized):
        dispatcher.dispatch("browser", ActionRequest("browser_click", {"selector": "button"}))
    assert adapter._page.target.calls == []


def test_approved_browser_click_executes():
    adapter = make_adapter()
    dispatcher = GuardedDispatcher(
        {"browser": adapter},
        approval_validator=lambda token, adapter_id, action, args: token == "approved",
    )
    result = dispatcher.dispatch(
        "browser", ActionRequest("browser_click", {"selector": "button"}, approval_token="approved")
    )
    assert result.success
    assert adapter._page.target.calls == [("click",)]


def test_navigation_rejects_non_http_urls():
    with pytest.raises(ValueError):
        make_adapter().execute(ActionRequest("browser_navigate", {"url": "file:///etc/passwd"}))
