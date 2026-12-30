from nour_ai_core.policy import ActionPolicy, Decision


def test_read_only_actions_are_allowed():
    result = ActionPolicy().evaluate("read_file", {"path": "notes.txt"})
    assert result.decision is Decision.ALLOW


def test_destructive_and_external_actions_require_approval():
    policy = ActionPolicy()
    for action in ("delete_file", "run_command", "publish_post", "purchase"):
        assert policy.evaluate(action).decision is Decision.REQUIRE_APPROVAL
        assert policy.evaluate(action, user_approved=True).decision is Decision.ALLOW


def test_security_bypass_is_denied_even_if_user_approved():
    result = ActionPolicy().evaluate("bypass_mfa", user_approved=True)
    assert result.decision is Decision.DENY


def test_unknown_action_fails_closed():
    assert ActionPolicy().evaluate("new_unreviewed_tool").decision is Decision.REQUIRE_APPROVAL
