# Using `prod-skills` with T3 Code

In **T3 Code**, you have **two complementary ways** to run external reviews under `prod-gate`, depending on whether you prioritize **live UI visibility** or **strict OS-level CLI sandboxing**:

## Mode 1: T3 Native `delegate_task` (`role: "review"`) — Live Visible in T3 UI *(Recommended for interactive sessions)*

Calling `ext-review` as a background shell command runs `codex exec` inside a terminal subprocess, so its reasoning and tool calls are opaque inside T3's UI until completion.

To watch the external reviewer's live reasoning, `git diff` commands, and findings inside a native T3 child thread while still passing deterministic `delivery-policy` enforcement:

1. Call `orchestrator_capabilities` once to pick a **different provider/model** from your main session (e.g., Codex / GPT when your main session is Gemini or Claude).
2. Capture immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`), write the review request brief to a non-committed file, and compute its SHA-256 (`expected_request_sha256` / `request_sha256`).
3. Start a child reviewer with `delegate_task`:
   - `role: "review"`
   - `target: { providerInstanceId: "<codex-provider>", model: "<gpt-model>", options: { reasoningEffort: "high" } }`
   - Include the exact `BASE`, `TARGET_TREE`, repo-wide `git diff` command, Contract, and `Non-Goals` in `task`, requiring `Verdict: LGTM` or `Verdict: Changes Requested` on line 1 followed by substantive review findings/rationale and the exact files/commands inspected.
4. After the child finishes, verify and build the structured receipt JSON (non-committed):
   - Save the child's verbatim review text to `output_file` and compute its UTF-8 `output_sha256` digest.
   - Verify the candidate tree was not mutated (`git write-tree == TARGET_TREE` and working tree matches the pre-review state) and record `working_tree_unchanged: true`.
   - Populate the required `orchestrator_delegate` receipt fields:
     - `review_channel`: `"orchestrator_delegate"`
     - `isolation_level`: `"orchestrator_delegate_readonly"`
     - `status`: `"ok"`, `verdict`: `"LGTM"` or `"Changes Requested"`, `gate_failures`: `[]`
     - `review_base`: `<BASE>`, `review_tree`: `<TARGET_TREE>`, `request_sha256`: `<sha256 of brief>` (must match `expected_request_sha256` in `delivery-record.json`)
     - `delegate_ref`: `<child thread/task ref>`, `reviewer_provider`: `<providerInstanceId>`, `reviewer_model`: `<model>`
     - `output_file`: `<path to saved review text>`, `output_sha256`: `<sha256 of review text>`
     - `working_tree_unchanged`: `true`
     - `inspection_evidence`: `{ "files_inspected": ["..."], "commands_run": ["..."] }` (at least one non-empty entry; bare one-line `Verdict: LGTM` fails closed)
5. Evaluate deterministically with:
   ```sh
   skills/prod-gate/scripts/delivery-policy evaluate \
     --record <delivery-record.json> \
     --receipt <receipt.json> \
     --gates <gates.json> \
     --min-isolation orchestrator_delegate_readonly
   ```
   This enforces the exact Priority 1 → 2 → 3 → `else` MECE rules, `max_fix_rounds = 2`, original-severity P0/P1 protections, and emits a transparency advisory noting that `orchestrator_delegate_readonly` is below `os_readonly_sandbox` (the default `--min-isolation os_readonly_sandbox` fails closed on delegate receipts). Always report the actual channel and isolation level honestly.
6. For follow-up rounds, open a new `delegate_task` with the prior findings, new tree OID, and delta diff (preserving `fix_attempts_used`).

> **Operational notes (subagent lifecycle, host delegation limits & E2E boundaries):**
> - Strict delegation is **not** universally executable on T3 Code because T3 injects a higher-priority runtime instruction: `"Fix small review findings yourself; start no delegate for them"`.
>   - For non-trivial implementation, rework, or post-review edits permitted by host rules, spawn a **fresh** implementation/fix subagent (or `delegate_task` only when cross-provider, settings, or worktree isolation is needed), and never send follow-up messages to a completed prior-turn native subagent after a `delegate_task` wakeup.
>   - When T3's higher-priority host instruction prohibits starting a delegate for small review findings, obey the host rule, keep the inline fix strictly bounded, and disclose transparently in the handoff that the host restriction prevented strict delegation.
> - Keep browser and host-privilege E2E checks (such as headless browser screenshot scripts) in the coordinator rather than inside sandboxed dev subagents, where restricted sandboxes can cause silent hangs.

## Mode 2: Bundled `skills/prod-gate/scripts/ext-review` CLI — Strict OS Read-Only Sandbox

Use `ext-review` directly when you need hardened subprocess isolation (`-s read-only --strict-config --ignore-user-config --ignore-rules`, zero MCP/hooks/plugins, immutable `output_sha256` receipts) or when running identically across Claude Code, Codex CLI, Cursor, and CI.

- Live progress inspection in T3: `ext-review` writes live JSONL events to `$(git rev-parse --git-common-dir)/ext-review/uid-<uid>/<binding>/attempts/<run_id>/events.jsonl` while running, which you can tail in a terminal pane if desired.
