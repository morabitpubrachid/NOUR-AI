import time

from nour_ai_core.approvals import ApprovalStore


def test_approval_is_bound_to_action_and_arguments_and_single_use(tmp_path):
    store = ApprovalStore(tmp_path / "approvals.sqlite3")
    args = {"target": "Publish", "text": "hello"}
    token = store.issue(task_id="task-1", adapter_id="chrome", action="browser_click",
                        arguments=args, ttl_seconds=60)

    assert store.validate_and_consume(token, "chrome", "browser_click", args, task_id="task-1")
    assert not store.validate_and_consume(token, "chrome", "browser_click", args, task_id="task-1")


def test_approval_cannot_be_reused_for_different_action_or_arguments(tmp_path):
    store = ApprovalStore(tmp_path / "approvals.sqlite3")
    token = store.issue(task_id="task-1", adapter_id="chrome", action="browser_click",
                        arguments={"target": "Save"})

    assert not store.validate_and_consume(token, "chrome", "browser_click",
                                          {"target": "Delete"}, task_id="task-1")
    assert not store.validate_and_consume(token, "chrome", "browser_type",
                                          {"target": "Save"}, task_id="task-1")
    assert store.validate_and_consume(token, "chrome", "browser_click",
                                      {"target": "Save"}, task_id="task-1")


def test_approval_rejects_wrong_task_and_expired_token(tmp_path):
    store = ApprovalStore(tmp_path / "approvals.sqlite3")
    token = store.issue(task_id="task-1", adapter_id="windows", action="run_command",
                        arguments={"command": "echo safe"}, ttl_seconds=1)
    assert not store.validate_and_consume(token, "windows", "run_command",
                                          {"command": "echo safe"}, task_id="task-2")
    time.sleep(1.05)
    assert not store.validate_and_consume(token, "windows", "run_command",
                                          {"command": "echo safe"}, task_id="task-1")


def test_revoke_removes_unconsumed_approval(tmp_path):
    store = ApprovalStore(tmp_path / "approvals.sqlite3")
    token = store.issue(task_id="task-1", adapter_id="windows", action="run_command",
                        arguments={})
    assert store.revoke(token)
    assert not store.validate_and_consume(token, "windows", "run_command", {}, task_id="task-1")
