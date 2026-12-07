---
name: prod-t3
description: >-
  Opt-in scheduling adapter for T3 Code sessions. Activate only on explicit
  prod-t3 invocation or when opted in via host/repo instructions AND verified T3
  session binding; never auto-activate merely because installed.
---

# T3 Code Delivery Adapter

Opt-in scheduling adapter for T3 Code sessions. Read repository instructions and the installed `prod-ship` and `prod-gate` skills; they own delivery phases, triage, circuit breakers, and commit authorization. Installing `prod-t3` makes it available only — never auto-activate merely because installed.

## 1. Activation, Host Ownership & Dispatch Availability

Activate `prod-t3` **ONLY** when:
- **Priority 2**: the user explicitly invokes `prod-t3` (or explicitly requests T3 delegated scheduling), **OR**
- **Priority 3**: the user explicitly opted into `prod-t3` via host or repository instructions **AND** both checks below succeed for the current session.

Keep **host ownership**, **dispatch availability**, and **review channel** strictly independent:

1. **Host Ownership (primary evidence)**:
   - Require BOTH T3-injected host runtime instructions **AND** trusted current-thread binding — e.g., read-only `t3_thread_configure({})` (omitting `threadId` and `modelSelection`) returning the bound current thread. Do **not** require `orchestrator_capabilities` or `parentThreadId == T3CODE_THREAD_ID` to establish host ownership.
   - **Shell variables (`T3CODE_THREAD_ID`, etc.)**: When present, cross-check for consistency against the bound current thread. Missing shell variables MUST NOT by themselves negate a bound T3 session; conflicting IDs MUST fail conservatively (do not auto-route).
   - `.t3` paths, environment variables alone, MCP tool names alone (external agents can connect to T3 MCP), and model/provider names are corroborating signals only and are **never** sufficient alone to claim T3 ownership.
   - When running the Antigravity provider inside T3 Code, T3 Code still owns the session — do **not** route to `prod-swarm`.
2. **Dispatch Availability**:
   - For same-provider/model tasks staying on the provider-native path, verify that a callable provider-native subagent tool is available in the current session — do **not** call `orchestrator_capabilities` for native-path tasks.
   - Reserve `orchestrator_capabilities` strictly for the pre-`delegate_task` availability check (call once before the first `delegate_task` call to verify `features.appOwnedSubagents` and available target providers/models).
   - If host ownership fails or the required dispatch path (native subagent tool or `delegate_task`) is unavailable:
     - **Priority 2 (explicit `prod-t3` request)**: report the exact failure reason and stop without silent fallback.
     - **Priority 3 (opt-in auto-routing)**: fall back cleanly to generic `prod-ship` without cross-routing.

## 2. Delegation Policy (Respecting T3 Host Rules)

Once `prod-t3` is active, a single coordinator owns delivery routing and runtime state — prevent duplicate dispatches or cross-host misrouting:

1. **Provider-native subagent vs. `delegate_task`**:
   - Same provider, available model, and no extra settings/worktree/background isolation → use a provider-native subagent (no `orchestrator_capabilities` call required).
   - Cross-provider, explicit model/reasoning settings, isolated worktree, or background delegation → verify via `orchestrator_capabilities` once, then use `delegate_task`.
2. **T3 runtime lifecycle & host limits**:
   - Respect T3's higher-priority inline small-fix rule when it applies: keep the inline edit strictly bounded and disclose transparently in handoff.
   - Never send follow-up messages to a completed prior-turn native subagent after a `delegate_task` wakeup; spawn a fresh subagent/delegate when new edits are needed.
   - Open a fresh `delegate_task` for each follow-up review round.
   - Keep browser and host-privilege E2E checks in the coordinator rather than inside sandboxed dev subagents.
3. **Phase chaining**:
   - Brief every implementation worker per `prod-ship` (starting commit OID, owned files, invariants, `Non-Goals`, targeted verification commands).
   - After implementation settles, chain `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate` against the exact pinned `BASE` and `TARGET_TREE`.

## 3. Review Channel (Independent)

1. **Default OS read-only sandbox (`ext-review`)**:
   - `prod-gate/scripts/ext-review` (`os_readonly_sandbox`) remains the default review channel and composes directly with `prod-t3` implementation dispatch.
2. **Optional T3 live UI delegate review (`orchestrator_delegate_readonly`)**:
   - Use only when live T3 UI visibility is preferred and lower isolation (`orchestrator_delegate_readonly`) is permitted by user/policy.
   - After all writers settle, pin immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`), and record pre-review working-tree state.
   - Save the exact UTF-8 review brief outside the checkout, compute its SHA-256 (`expected_request_sha256` / `request_sha256`), and dispatch a fresh cross-provider `delegate_task(role: "review")` targeting that exact `BASE`, `TARGET_TREE`, and brief.
   - After completion, verify `working_tree_unchanged: true`, save raw UTF-8 review bytes to a regular non-symlink `output_file` and compute `output_sha256`, verify the original `task` brief body in T3 child thread readback matches `request_sha256` byte-for-byte (accounting for any fixed role prefix T3 prepends to `user_message`), record `delegate_ref`, `reviewer_provider`, `reviewer_model` (MUST record verified actual executed-model evidence via `executedModel` from T3 child thread readback), and non-empty `inspection_evidence`, and evaluate using [references/receipt.md](references/receipt.md) with `delivery-policy evaluate --min-isolation orchestrator_delegate_readonly`.
   - Missing or ambiguous evidence — including missing or ambiguous `executedModel` evidence — MUST be treated as a `REVIEWER_GAP` (recorded in `gate_failures` before `delivery-policy` evaluation) and NEVER substituted with the requested `model` parameter. Follow `prod-gate` for 4-state triage, follow-up rounds, and commit authorization, and report the actual isolation level and advisory honestly.

Language: Reply in the user's language; match the target repository's existing documentation language.
