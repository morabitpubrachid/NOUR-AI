# NOUR AI — Repository Map and First Engineering Tasks

> Evidence-based navigation guide for the current branch. This file identifies real files found in the repository; it is not a claim that every subsystem is complete or connected end-to-end.

## Working location

- Repository: `morabitpubrachid/NOUR-AI`
- Work branch: `nour-ai/claude-inspired-ui`
- Existing PR: https://github.com/morabitpubrachid/NOUR-AI/pull/2
- Read alongside:
  - `CLAUDE_ENGINEERING_HANDOFF.md`
  - `CLAUDE_REVIEW_AND_SUPERIORITY_PROTOCOL.md`

Do all implementation on the feature branch. Do not push directly to `main`. Preserve the current product and user data.

## 1. Verified repository map

| Area | Existing file(s) | What the code currently indicates | Required next verification |
|---|---|---|---|
| Web/mobile chat UI | `nour-ai-web/index.html`, `style.css`, `app.js` | Browser-based chat interface, conversation history and project/memory UI are present. | Trace every visible control to a real backend action; test mobile layouts and error states. |
| Voice UI | `nour-ai-web/voice.js` | Browser speech recognition and speech synthesis are used when supported by the browser. | Verify supported browsers, permission denial, interruption, language selection, and real device behavior. |
| Local model selection | `nour-ai-web/models.py` | Static RAM-tier selection for Qwen GGUF model IDs and a suggested llama-server command. | Verify model availability, actual free RAM, quantization, context/KV cache, device compatibility, vision/audio/tool capabilities, and real load tests. Total system RAM alone is not sufficient evidence of safe fit. |
| Model invocation | `nour-ai-web/agent.py` | `ask_model` calls an OpenAI-compatible `/v1/chat/completions` endpoint at `NOUR_LLM_URL`; default is local loopback. | Verify streaming, cancellation, timeouts, errors, model identity, and whether any non-local provider is actually configured. |
| Web chat model proxy | `nour-ai-web/server.py` | Exposes a restricted model proxy for `/v1/models` and `/v1/chat/completions`. | Verify authentication, request limits, host/origin checks, malformed inputs, and separation between ordinary chat and agent tasks. |
| Agent planning and roles | `nour-ai-web/agent.py` | Defines planner/verifier prompts and `files`, `browser`, `windows`, `system`, `general` tool-role sets; optional team mode is controlled by `NOUR_TEAM`. | Verify that roles are genuinely isolated, each receives only intended tools, planner output is validated, and verifier checks evidence rather than claims. |
| Legacy tool execution | `nour-ai-web/agent.py` | Implements file, browser, desktop, shell, app and memory actions; its own `SAFE` set and `needs_approval` determine the interactive approval prompt. | Audit every tool and argument, path boundary, command execution, browser navigation and approval lifecycle. Add adversarial tests. |
| Browser implementation | `nour-ai-web/browser_ui.py`, `nour_ai_core/browser.py` | Two browser-related implementations exist: legacy browser UI and optional Playwright adapter. | Decide whether both are needed; document which is active and avoid duplicated policy paths. |
| Desktop implementation | `nour-ai-web/windows_ui.py`, `nour_ai_core/desktop.py` | Windows UI integration and an optional PyAutoGUI adapter exist. | Verify platform support, permissions, safe coordinates, accessibility, and the actual active execution path. |
| Shared adapter contracts | `nour_ai_core/adapters.py` | Defines adapter capability/request/observation contracts and a `GuardedDispatcher` that checks connection, capabilities, permission state and policy. | Determine whether production task execution actually routes through this dispatcher. Do not assume the existence of the module means it is active. |
| Action policy | `nour_ai_core/policy.py` | Defines read-only, local-safe, approval-required and denied action classes; unknown actions fail closed. | Verify every real tool name maps correctly to the policy taxonomy; test aliases and mismatches. |
| Scoped approvals | `nour_ai_core/approvals.py` | Defines SQLite-backed single-use tokens scoped to task, adapter, action and argument digest. | Verify issuance, display, binding to the authenticated user, validation, consumption, expiry and revocation in the live execution path. |
| Plan execution | `nour_ai_core/runtime.py` | Defines a checkpointed `PlanExecutor` over the guarded dispatcher. | Verify whether it is used by the active agent/server; test checkpoint tampering, replay and postconditions. |
| Persistent tasks | `nour_ai_core/task_store.py`, `worker.py`, `worker_service.py` | SQLite queue, leases, retries, checkpoints, task events and worker loop are present. | Test concurrency, cancellation, lease expiry, retries, duplicate execution and crash recovery. |
| Encryption | `nour_ai_core/vault.py` | Provides Fernet encryption with Windows DPAPI key protection and an unencrypted fallback if the dependency is unavailable. | Decide whether unencrypted fallback is acceptable; test key loss, migration, permissions, backups and recovery. |
| Paired phone transport | `nour-ai-web/remote.py` | Optional LAN link with TLS certificate fingerprint and bearer token, disabled unless `NOUR_LAN=1`. | Audit pairing secrecy, token rotation/revocation, rate limiting, network exposure and authorization per route. |
| CI | `.github/workflows/nour-ai-ui-check.yml`, `.github/workflows/nour-ai-core-tests.yml`, `.github/workflows/nour-ai-test.yml`, `.github/workflows/test.yaml`, `.github/workflows/lint.yml` | Multiple workflows exist; the PR also adds a UI syntax/structure/model-tier workflow. | Inventory triggers and required checks. Confirm the current PR head actually runs the intended test suites. Do not treat static string checks as behavioral E2E tests. |

## 2. Where to put and connect the "brains"

Use these existing locations as the starting architecture, then refactor only when tests and code evidence justify it:

1. **Provider adapter boundary:** start with `nour-ai-web/agent.py:ask_model` and `nour-ai-web/models.py`. Extract provider/runtime calls behind a typed provider interface in `nour_ai_core/` (or the project's established equivalent). Keep local llama.cpp/OpenAI-compatible transport as one adapter. Do not put provider-specific calls in UI components or role prompts.
2. **Model registry:** evolve `nour-ai-web/models.py` into, or replace it with, a tested registry that describes actual model IDs, runtime, modalities, context, tool support, hardware requirements and availability. Keep measured device-fit separate from marketing labels and static RAM tiers.
3. **Router:** add a policy-based router beside the provider interface. Select by required capability, privacy mode, latency, cost, device capacity and verified health. Return route diagnostics without exposing secrets.
4. **Agent/role orchestration:** begin from `nour-ai-web/agent.py` (`PLANNER`, `VERIFIER`, `ROLES`, `Task`). Define explicit typed role contracts and bounded tool sets. Keep the planner and verifier from granting permissions or authorizing their own actions.
5. **Memory and task context:** distinguish browser localStorage chat/project notes in `nour-ai-web/app.js` from agent `memory.txt`, task checkpoints and SQLite task events in `nour_ai_core/task_store.py`. Define provenance, encryption, consent, retention, export and deletion for each store.
6. **Tool authorization:** make `nour_ai_core/policy.py`, `approvals.py`, `adapters.py` and `runtime.py` the intended central enforcement path if compatible with the current design. Verify whether `nour-ai-web/agent.py` currently bypasses these abstractions through its own `needs_approval` and `execute` methods. If it does, unify or formally justify the split before adding more tools.
7. **Evaluation:** use `nour-ai-web/eval_real.py` and existing test directories as the starting points. Build a repeatable suite for model quality, routing, role handoffs, tool correctness, injection resistance, latency and device resource use. Keep raw results and model/hardware versions.

## 3. First high-priority investigation — execution-path consistency

A key question is whether the older interactive `Task` implementation in `nour-ai-web/agent.py` and the newer guarded abstractions under `nour_ai_core/` are connected or are parallel systems.

The visible source currently shows:
- `nour-ai-web/server.py` creates `Task(...)` from `nour-ai-web/agent.py` for the worker handler.
- `nour-ai-web/agent.py` implements its own tool execution and interactive approval wait.
- `nour_ai_core/adapters.py`, `policy.py`, `approvals.py` and `runtime.py` define a separate guarded execution architecture.

**Do not assume a security defect solely from this observation.** Trace imports, constructors, runtime wiring and tests to establish whether the guarded architecture is used by live actions. If the active path is separate, prioritize a minimal, backwards-compatible integration or a documented, tested justification. Test that no mutation can run without a valid user approval bound to the exact task/action/arguments, and that prompt-injected content cannot cause approval or bypass policy.

## 4. Required tests and evidence to locate

Inspect the contents of:
- `tests/nour_ai_core/`
- `tests/ci/`
- `nour-ai-web/tests/`

At minimum verify tests for:
- provider response parsing, timeouts, cancellation and fallback;
- model registry accuracy and RAM/resource selection;
- planner JSON validation, role isolation and verifier correctness;
- approval replay, expiry, task mismatch, argument tampering and concurrent consumption;
- workspace path traversal and symlink escape;
- prompt injection in files, browser pages, screenshots and tool output;
- task lease expiry, retry, cancellation and duplicate execution;
- vault unavailable/key loss and encrypted/legacy data compatibility;
- phone pairing, invalid tokens, rate limiting and unauthorized routes;
- UI chat, memory, project, attachment, voice and approval flows on mobile.

For each claimed capability, state one of: **VERIFIED**, **PARTIALLY VERIFIED**, **NOT IMPLEMENTED**, or **UNKNOWN — NEEDS EVIDENCE**. Attach exact test names, commands, logs or runtime observations.

## 5. First work session deliverables

Before broad implementation, post in PR #2:
1. A concise architecture diagram or text flow for chat, agent tasks, tools/approvals, memory and local model runtime.
2. The repository map above, corrected where further inspection changes it.
3. A ranked gap report, with exact paths and evidence. Highlight any duplicated or disconnected execution/security layers.
4. Baseline build/test/lint results, including failures and missing dependencies.
5. A proposed minimal first implementation batch, its acceptance criteria and regression tests.

Then implement the first safe, high-impact batch. Update the PR with evidence at each checkpoint. No broad rewrite, no unsupported feature claims, no direct `main` changes, and no deployment or destructive/data-changing operation without owner approval.


## 6. CI evidence observed for PR head `e7de01efaa9c8d1166b35a213e16946371ffc26e`

Observed GitHub Actions runs for the PR head (2026-12-31; statuses can change after this snapshot):

- **NOUR AI UI checks** — completed, success. This validates JS syntax, Python/launcher syntax, static model-tier assertions, and selected UI/proxy structure checks. It is not a browser E2E test.
- **NOUR AI core tests** — completed, success. Workflow runs `python -m pytest tests/nour_ai_core -q` on Python 3.11.
- **lint** — completed, failure in the `code-style` job. The failure is because pre-commit hooks modified files, not because the shown hooks reported remaining violations: Ruff fixed one issue and Ruff formatter reformatted two files. The exact auto-fixes reported were in `nour-ai-web/agent.py` and `nour-ai-web/server.py`. The `syntax-errors` and `type-checker` jobs passed.
- **test** — was still in progress when inspected. Ubuntu Python 3.11/3.12/3.13/3.14 and Windows jobs were running; Chrome job was in progress. Do not call the test workflow green until its final conclusion is checked.
- **package** — queued at the time of inspection.

### Required CI follow-up

1. Run `pre-commit run --all-files` on the feature branch and commit the deterministic formatting/import-order changes it reports. Do not manually copy log snippets as code edits.
2. Re-run the full PR checks and verify each final workflow conclusion, including test and package.
3. Inspect the lint diff carefully before committing; formatting-only changes should not alter behavior.
4. Record the final run URLs/IDs and exact conclusions in the PR. A successful UI structure check is not proof of browser behavior or model quality.
5. Do not merge while any required check is failed, queued, or in progress.
