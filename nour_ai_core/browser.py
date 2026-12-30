"""Optional visible Chromium adapter backed by Playwright.

Install separately with: python -m pip install playwright
Then install a browser with: python -m playwright install chromium
This adapter launches an isolated visible browser; it does not attach to a user's
existing Chrome profile or access saved passwords/cookies.
"""
from __future__ import annotations

import time
from typing import Any, Mapping
from urllib.parse import urlsplit

from .adapters import ActionObservation, ActionRequest, AdapterCapabilities


class BrowserUnavailable(RuntimeError):
    pass


class PlaywrightBrowserAdapter:
    def __init__(self, *, adapter_id: str = "browser", headless: bool = False):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise BrowserUnavailable(
                "Playwright is not installed; install it explicitly to enable browser control"
            ) from error
        self.adapter_id = adapter_id
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=headless)
            self._page = self._browser.new_page()
            self._page.set_default_timeout(10000)
        except Exception:
            self._playwright.stop()
            raise

    @property
    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            adapter_id=self.adapter_id,
            platform="chromium",
            actions=frozenset({
                "browser_read", "browser_screenshot", "browser_navigate",
                "browser_click", "browser_type", "browser_press",
            }),
            permission_state={
                "action:browser_read": True,
                "action:browser_screenshot": True,
                "action:browser_navigate": True,
                "action:browser_click": True,
                "action:browser_type": True,
                "action:browser_press": True,
            },
            connected=not self._browser.is_connected(),
        )

    def observe(self) -> Mapping[str, Any]:
        return {
            "url": self._page.url,
            "title": self._page.title(),
            "text": self._page.locator("body").inner_text(timeout=5000)[:12000],
            "captured_at": time.time(),
        }

    def execute(self, request: ActionRequest) -> ActionObservation:
        action, args = request.action, request.arguments
        if action == "browser_read":
            return ActionObservation(self.adapter_id, action, True, "Read visible page.", self.observe())
        if action == "browser_screenshot":
            image = self._page.screenshot(type="png")
            import base64
            return ActionObservation(self.adapter_id, action, True, "Captured browser screenshot.", {
                "image_png_base64": base64.b64encode(image).decode("ascii"),
                "url": self._page.url,
            })
        if action == "browser_navigate":
            url = args.get("url")
            if not isinstance(url, str):
                raise ValueError("url must be a string")
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError("only absolute http/https URLs are allowed")
            response = self._page.goto(url, wait_until="domcontentloaded")
            return ActionObservation(self.adapter_id, action, True, "Navigation completed.", {
                "url": self._page.url,
                "http_status": response.status if response else None,
                "title": self._page.title(),
            })
        if action in {"browser_click", "browser_type", "browser_press"}:
            selector = args.get("selector")
            if not isinstance(selector, str) or not selector.strip() or len(selector) > 500:
                raise ValueError("a non-empty selector of at most 500 characters is required")
            target = self._page.locator(selector).first
            if action == "browser_click":
                target.click()
                summary = "Clicked the selected page element."
            elif action == "browser_type":
                value = args.get("text")
                if not isinstance(value, str) or len(value) > 4000:
                    raise ValueError("text must be a string of at most 4000 characters")
                target.fill(value)
                summary = f"Filled the selected field with {len(value)} characters."
            else:
                key = args.get("key")
                if not isinstance(key, str) or key.lower() not in {
                    "enter", "tab", "escape", "backspace", "delete", "arrowup",
                    "arrowdown", "arrowleft", "arrowright",
                }:
                    raise ValueError("key is not in the permitted key set")
                target.press(key)
                summary = f"Pressed {key} on the selected element."
            return ActionObservation(self.adapter_id, action, True, summary, {"url": self._page.url})
        raise ValueError(f"Unsupported browser action: {action}")

    def close(self) -> None:
        try:
            self._browser.close()
        finally:
            self._playwright.stop()
