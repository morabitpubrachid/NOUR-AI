"""Optional visible desktop adapter backed by PyAutoGUI.

Install the optional dependency with: python -m pip install pyautogui
The adapter never launches itself, hides the cursor, or bypasses OS prompts.
Mutating actions must be routed through GuardedDispatcher for policy approval.
"""
from __future__ import annotations

import base64
import io
import platform
import time
from typing import Any, Mapping

from .adapters import ActionObservation, ActionRequest, AdapterCapabilities


class DesktopUnavailable(RuntimeError):
    pass


class PyAutoGUIDesktopAdapter:
    """Visible screen/mouse/keyboard adapter; import remains safe without PyAutoGUI."""

    def __init__(self, *, adapter_id: str = "desktop", backend: Any | None = None):
        self.adapter_id = adapter_id
        if backend is None:
            try:
                import pyautogui as backend  # type: ignore[no-redef]
            except Exception as error:
                raise DesktopUnavailable(
                    "PyAutoGUI or a supported graphical display is unavailable"
                ) from error
        self.backend = backend
        self.backend.FAILSAFE = True
        self.backend.PAUSE = 0.15

    @property
    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            adapter_id=self.adapter_id,
            platform=platform.system().lower(),
            actions=frozenset({
                "read_screen", "mouse_click", "type_text", "press_key",
                "scroll", "move_mouse",
            }),
            permission_state={
                "action:read_screen": True,
                "action:mouse_click": True,
                "action:type_text": True,
                "action:press_key": True,
                "action:scroll": True,
                "action:move_mouse": True,
            },
            connected=True,
        )

    def observe(self) -> Mapping[str, Any]:
        image = self.backend.screenshot()
        width, height = image.size
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return {
            "platform": platform.system(),
            "screen_width": width,
            "screen_height": height,
            "captured_at": time.time(),
            "image_png_base64": base64.b64encode(buffer.getvalue()).decode("ascii"),
        }

    def execute(self, request: ActionRequest) -> ActionObservation:
        action, args = request.action, request.arguments
        if action == "read_screen":
            snapshot = self.observe()
            return ActionObservation(self.adapter_id, action, True, "Screen captured.", snapshot)
        width, height = self.backend.size()
        if action in {"mouse_click", "move_mouse"}:
            x, y = self._coordinates(args, width, height)
            if action == "mouse_click":
                clicks = int(args.get("clicks", 1))
                if clicks not in (1, 2):
                    raise ValueError("clicks must be 1 or 2")
                self.backend.click(x=x, y=y, clicks=clicks)
                summary = f"Clicked at ({x}, {y})."
            else:
                self.backend.moveTo(x, y)
                summary = f"Moved pointer to ({x}, {y})."
        elif action == "type_text":
            value = args.get("text")
            if not isinstance(value, str) or len(value) > 4000:
                raise ValueError("text must be a string of at most 4000 characters")
            self.backend.write(value)
            summary = f"Typed {len(value)} characters."
        elif action == "press_key":
            key = args.get("key")
            if not isinstance(key, str) or key.lower() not in {
                "enter", "tab", "esc", "escape", "backspace", "delete",
                "up", "down", "left", "right", "home", "end",
                "pageup", "pagedown", "space",
            }:
                raise ValueError("key is not in the permitted single-key set")
            self.backend.press(key.lower())
            summary = f"Pressed {key.lower()}."
        elif action == "scroll":
            amount = args.get("amount")
            if not isinstance(amount, int) or isinstance(amount, bool) or not -10 <= amount <= 10:
                raise ValueError("scroll amount must be an integer between -10 and 10")
            x, y = self._coordinates(args, width, height, defaults=True)
            self.backend.moveTo(x, y)
            self.backend.scroll(amount)
            summary = f"Scrolled {amount} unit(s)."
        else:
            raise ValueError(f"Unsupported desktop action: {action}")
        return ActionObservation(self.adapter_id, action, True, summary, {
            "screen_width": width, "screen_height": height,
        })

    @staticmethod
    def _coordinates(
        args: Mapping[str, Any], width: int, height: int, *, defaults: bool = False
    ) -> tuple[int, int]:
        x = args.get("x", width // 2 if defaults else None)
        y = args.get("y", height // 2 if defaults else None)
        if (not isinstance(x, int) or isinstance(x, bool)
                or not isinstance(y, int) or isinstance(y, bool)):
            raise ValueError("x and y must be integer screen coordinates")
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("coordinates are outside the visible screen")
        return x, y
