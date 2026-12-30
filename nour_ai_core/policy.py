"""Fail-closed action policy for NOUR AI tool adapters.

This module classifies intent before an adapter performs an action. It does not
execute tools or replace OS permissions. Unknown actions require user approval.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping


class Decision(str, Enum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    reason: str
    action: str


# These operations are observational and do not intentionally mutate external state.
_READ_ONLY = frozenset({
    "list_files", "read_file", "list_directory", "read_screen",
    "get_active_window", "browser_read", "browser_screenshot",
    "get_task_status", "search_web",
})
# Limited local operations which are generally reversible or non-destructive.
_LOCAL_SAFE = frozenset({"make_folder", "create_new_file", "save_checkpoint"})
# External or consequential operations are always gated.
_APPROVAL = frozenset({
    "write_file", "overwrite_file", "delete_file", "run_command",
    "mouse_click", "type_text", "press_key", "scroll", "move_mouse",
    "browser_navigate",
    "open_app", "open_url", "browser_click", "browser_type",
    "send_message", "publish_post", "create_account", "submit_form",
    "install_software", "change_settings", "accessibility_action",
    "purchase", "payment", "transfer_funds", "change_credentials",
    "change_security_settings", "share_file", "upload_file",
})
# Requests to defeat security boundaries are never made available through this policy.
_DENIED = frozenset({
    "bypass_captcha", "bypass_mfa", "steal_credentials",
    "disable_security_controls", "evade_os_permissions",
})


class ActionPolicy:
    """Conservative policy; unknown action names fail closed to approval."""

    def evaluate(
        self,
        action: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        user_approved: bool = False,
    ) -> PolicyResult:
        name = action.strip().lower()
        if not name:
            return PolicyResult(Decision.DENY, "Action name is empty.", name)
        if name in _DENIED:
            return PolicyResult(Decision.DENY, "Security-boundary bypass is not permitted.", name)
        if name in _READ_ONLY:
            return PolicyResult(Decision.ALLOW, "Read-only operation.", name)
        if name in _LOCAL_SAFE:
            return PolicyResult(Decision.ALLOW, "Limited local operation.", name)
        if name in _APPROVAL or not user_approved:
            if user_approved:
                return PolicyResult(Decision.ALLOW, "User approval supplied for this action.", name)
            return PolicyResult(Decision.REQUIRE_APPROVAL, "User approval is required before execution.", name)
        return PolicyResult(Decision.REQUIRE_APPROVAL, "Unknown actions require explicit approval.", name)
