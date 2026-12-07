# Using `prod-skills` with T3 Code

T3 Code scheduling is provided by the standalone optional skill [skills/prod-t3/SKILL.md](../../skills/prod-t3/SKILL.md) (with its self-contained delegate receipt guide in [skills/prod-t3/references/receipt.md](../../skills/prod-t3/references/receipt.md)).

## Install & Opt-In Enablement

```sh
# Install the full suite (makes optional adapters available only)
npx skills add takboo/prod-skills

# Or install just the standalone T3 adapter alongside core skills
npx skills add takboo/prod-skills --skill prod-t3
```

Installing `prod-t3` makes it available only — it never auto-activates merely because it is installed. Enable it in either of two ways:

- **Explicit per-request invocation (Priority 2)**: Invoke `$prod-t3` directly. If T3 session binding or required dispatch availability fails, the coordinator explains why clearly and stops without silent fallback.
- **Opt-in host/repo enablement (Priority 3)**: Opt into `prod-t3` in your T3 host user instructions or repository `AGENTS.md`. Ordinary delivery prompts then route through `prod-t3` only after **host ownership** and **dispatch availability** for the required dispatch path (a callable provider-native subagent tool on the native path, or `orchestrator_capabilities` before `delegate_task`) verify for the current session; otherwise they fall back cleanly to harness-agnostic `prod-ship`.

## Three Independent Concerns

1. **Host Ownership (primary evidence)**:
   - Requires BOTH T3-injected host runtime instructions **AND** trusted current-thread binding — e.g., read-only `t3_thread_configure({})` (omitting `threadId` and `modelSelection`) returning the bound current thread. Host ownership does **not** require `orchestrator_capabilities` or `parentThreadId == T3CODE_THREAD_ID`.
   - **Shell variables (`T3CODE_THREAD_ID`, etc.)**: When present, cross-check for consistency against the bound thread. Missing shell variables do not by themselves negate a bound T3 session; conflicting IDs fail conservatively (do not auto-route).
   - `.t3` paths, environment variables alone, MCP tool names alone (external agents can connect to T3 MCP), and model/provider names are corroborating signals only and never sufficient alone.
   - When running the Antigravity provider inside T3 Code, T3 Code still owns the session — do not route to `prod-swarm`.
2. **Dispatch Availability & Delegation Rules**:
   - For same-provider/model tasks staying on the native path, verify that a callable provider-native subagent tool is available in the current session without calling `orchestrator_capabilities`.
   - Reserve `orchestrator_capabilities` strictly for the pre-`delegate_task` availability check (call once before the first `delegate_task` call to check `features.appOwnedSubagents` and available target providers/models).
   - When the required dispatch path is unavailable, apply the Priority 2 explicit-request stop (report the exact failure reason without silent fallback) or Priority 3 opt-in fallback to generic `prod-ship`.
   - Same provider, available model, and no extra settings/worktree/background isolation → provider-native subagent.
   - Cross-provider, explicit model/reasoning settings, isolated worktree, or background delegation → `delegate_task`.
   - Respect T3's higher-priority inline small-fix instruction when applicable (keep bounded and disclose transparently in handoff); never send follow-up messages to a completed prior-turn native subagent after a `delegate_task` wakeup; open a fresh `delegate_task` for each follow-up review round; keep browser and host-privilege E2E checks in the coordinator rather than inside sandboxed dev subagents.
3. **Review Channel (independent from scheduling)**:
   - Scheduling implementation through `prod-t3` composes directly with either review channel below.

## Provider Verification Status

- **T3 + Codex**: Primary supported surface (`t3_thread_configure({})` thread binding, `orchestrator_capabilities`, and `delegate_task(role: "review")` cross-provider review receipt verified; full new-session opt-in skill discovery and routing requires per-host integration verification).
- **T3 + Antigravity**: Observed shell-variable and MCP tool-exposure inconsistencies; remains **unverified** until explicitly tested end-to-end.

## Review Channel Composition

### Default: Bundled `skills/prod-gate/scripts/ext-review` CLI — Strict OS Read-Only Sandbox

`prod-gate/scripts/ext-review` (`os_readonly_sandbox`) remains the default review channel and composes directly with `prod-t3` implementation dispatch. Use it when you want hardened subprocess isolation (`-s read-only --strict-config --ignore-user-config --ignore-rules`, zero MCP/hooks/plugins, immutable `output_sha256` receipts) or identical behavior across Claude Code, Codex CLI, Cursor, and CI.

- Live progress inspection in T3: `ext-review` writes live JSONL events to `$(git rev-parse --git-common-dir)/ext-review/uid-<uid>/<binding>/attempts/<run_id>/events.jsonl` while running, which you can tail in a terminal pane if desired.

### Optional: T3 Native `delegate_task` (`role: "review"`) — Live Visible in T3 UI

When live T3 UI visibility is preferred and lower isolation (`orchestrator_delegate_readonly`) is permitted by user/policy:

1. Pin immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`), write the review brief outside the checkout, and compute its UTF-8 SHA-256 (`expected_request_sha256` / `request_sha256`).
2. Dispatch a fresh cross-provider `delegate_task` (`role: "review"`) against `BASE`, `TARGET_TREE`, and the exact brief, requiring `Verdict: LGTM` or `Verdict: Changes Requested` on line 1 followed by substantive findings and inspected files/commands.
3. Verify the working tree is unchanged (`working_tree_unchanged: true`), save raw UTF-8 review bytes (`output_file` + `output_sha256`), verify the original `task` brief body in T3 child thread readback matches `request_sha256` byte-for-byte (T3 may prepend a fixed role prefix to `user_message` while keeping the `task` body verbatim), record `delegate_ref`, `reviewer_provider`, `reviewer_model` (MUST record verified actual executed-model evidence via `executedModel` from T3 child thread readback; missing or ambiguous `executedModel` evidence MUST be treated as a `REVIEWER_GAP` recorded in `gate_failures` before `delivery-policy` evaluation and NEVER substituted with the requested `model` parameter), and non-empty `inspection_evidence`, and evaluate per [skills/prod-t3/references/receipt.md](../../skills/prod-t3/references/receipt.md):
   ```sh
   skills/prod-gate/scripts/delivery-policy evaluate \
     --record <delivery-record.json> \
     --receipt <receipt.json> \
     --gates <gates.json> \
     --min-isolation orchestrator_delegate_readonly
   ```
4. Always report the actual channel, isolation level, and lower-isolation transparency advisory honestly. Open a fresh `delegate_task` for each follow-up round while preserving `fix_attempts_used`.
