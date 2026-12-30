# NOUR AI — Engineering handoff (foundation branch)

## Purpose
This branch extends `nour-ai-phone-app`; it is not a replacement. Preserve the existing local Qwen/llama.cpp path.
Do not modify VibeX or unrelated Browser Use upstream code.

## Foundation components
- `TaskStore`: SQLite task queue, atomic claims, expiring leases, checkpoints, idempotent events, retry budgets, pause/resume/cancel.
- `Worker`: lease heartbeat, checkpoint-based resume, retry classification and bounded exponential backoff with jitter.
- `ActionPolicy`: fail-closed policy; unknown and consequential actions require approval; security-boundary bypasses are denied.
- `adapters`: device adapter protocol, explicit capabilities/permissions and guarded dispatch.
- `runtime.PlanExecutor`: bounded structured plan execution, postcondition verification and per-step checkpointing.
- `ApprovalStore`: durable, single-use approvals bound to task, adapter, action and canonical argument digest. Only token hashes are persisted; tokens expire and can be revoked.
- Tests exist for the above primitives, but must be run in CI or a local Python environment before claiming they pass.

## Important integration detail for approvals
`GuardedDispatcher` accepts an approval-validator callback with the arguments
`(token, adapter_id, action, arguments)`. When integrating a task, bind the validator to that task's ID, for example
with a closure calling `ApprovalStore.validate_and_consume(..., task_id=current_task_id)`. Do not accept a generic
boolean or arbitrary non-empty string as approval. The token must be consumed atomically, must match the exact
action and arguments, and must not be reusable. Never put raw approval tokens in logs, task events or checkpoints.
Do not issue approvals for CAPTCHA/MFA bypass, credential theft, disabling security controls or evading OS permissions.

## Existing project reality
- `nour-ai-web/app.js` is a local chat UI using an OpenAI-compatible endpoint.
- `nour-ai-web/agent.py` remains a legacy in-memory prototype with a 12-step ceiling.
- `nour-ai-web/server.py` still needs integration with the persistent queue and approval store.
- Real visible Windows/Android control and complete browser automation must not be claimed until concrete adapters,
  OS permission flows and end-to-end tests exist.
- Keep the repository's upstream Browser Use package metadata unchanged.

## Required Claude work
1. Integrate `TaskStore`, `Worker`, `PlanTaskHandler` and `ApprovalStore` into the server/API. Persist tasks,
   checkpoints, events, approval requests and cancellation across restarts. Never log secrets.
2. Replace the in-memory singleton task with durable worker execution and verified checkpoint resume.
3. Implement concrete visible Windows, Android and browser adapters against `DeviceAdapter`; expose permission state
   and fail closed when disconnected or unpermissioned.
4. Add task-scoped approval issuance/consumption to the final dispatch boundary. Approval must be single-use,
   expiring and bound to exact task/action/arguments.
5. Add planner/executor/verifier stages. Treat web pages, files and tool output as untrusted data.
6. Add Darija/Arabic/French/English voice interfaces, clearly disclosing cloud speech processing; retain offline paths where supported.
7. Keep specialist agent interfaces modular; do not claim model connections until configured and tested.
8. Add integration tests using fake adapters and temporary databases. Do not make real purchases, create real accounts,
   or perform destructive actions in tests.
9. Run `python -m pytest tests/nour_ai_core -q` and report exact results. Add Windows/Android device tests only on
   suitable hardware and clearly separate mocked from real-device verification.
10. Update setup documentation and an evidence-based capability matrix. No hidden paid API, subscription or cloud dependency.

## Definition of done
- Tasks survive server restart and resume from the last verified checkpoint.
- Expired worker leases can be reclaimed without stale workers mutating task state.
- Approval records persist, are scoped, expire and can be consumed only once.
- Windows/Android capabilities are marked unavailable until real adapters and permission flows are tested.
- Existing local model and phone UI continue to work.
