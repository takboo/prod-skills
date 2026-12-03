# Using `prod-skills` with T3 Code

In **T3 Code**, you have **two complementary ways** to run external reviews under `delivery-gate`, depending on whether you prioritize **live UI visibility** or **strict OS-level CLI sandboxing**:

## Mode 1: T3 Native `delegate_task` (`role: "review"`) — Live Visible in T3 UI *(Recommended for interactive sessions)*

Calling `ext-review` as a background shell command runs `codex exec` inside a terminal subprocess, so its reasoning and tool calls are opaque inside T3's UI until completion.

To watch the external reviewer's live reasoning, `git diff` commands, and findings inside a native T3 child thread:

1. Call `orchestrator_capabilities` once to pick a **different provider/model** from your main session (e.g., Codex / GPT when your main session is Gemini or Claude).
2. Capture immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`).
3. Start a child reviewer with `delegate_task`:
   - `role: "review"`
   - `target: { providerInstanceId: "<codex-provider>", model: "<gpt-model>", options: { reasoningEffort: "high" } }`
   - Include the exact `BASE`, `TARGET_TREE`, repo-wide `git diff` command, Contract, and `Non-Goals` in `task`, requiring `Verdict: LGTM` or `Verdict: Changes Requested` on line 1.
4. Feed the child reviewer's structured result + your `delivery-record.json` + same-tree gate results into `skills/delivery-gate/scripts/delivery-policy evaluate` to enforce the exact Priority 1 → 2 → 3 → `else` MECE rules, `max_fix_rounds = 2`, and original-severity P0/P1 protections.
5. For follow-up rounds, open a new `delegate_task` with the prior findings, new tree OID, and delta diff (preserving `fix_attempts_used`).

## Mode 2: Bundled `skills/delivery-gate/scripts/ext-review` CLI — Strict OS Read-Only Sandbox

Use `ext-review` directly when you need hardened subprocess isolation (`-s read-only --strict-config --ignore-user-config --ignore-rules`, zero MCP/hooks/plugins, immutable `output_sha256` receipts) or when running identically across Claude Code, Codex CLI, Cursor, and CI.

- Live progress inspection in T3: `ext-review` writes live JSONL events to `$(git rev-parse --git-common-dir)/ext-review/uid-<uid>/<binding>/attempts/<run_id>/events.jsonl` while running, which you can tail in a terminal pane if desired.
