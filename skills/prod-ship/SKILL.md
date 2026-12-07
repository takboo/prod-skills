---
name: prod-ship
description: >-
  Coordinate end-to-end delivery for non-trivial features, refactors, and
  bugfixes: keep the main session at architectural altitude, delegate
  implementation and independent read-only review separately, and automatically
  chain prod-audit, prod-settle, prod-verify, and prod-gate before commit.
---

# Autopilot Delivery Coordinator

Default delivery workflow for non-trivial features, refactors, and bugfixes. Ground every run in L1 authority (`AGENTS.md`, `docs/README.md`, `docs/workflow.md`) and any active L2 plan (`docs/plans/<slug>.md`) before dispatching work.

## 1. Host-Adaptive Delegation (Keep Main Session Clean)

1. **Coordinator owns architecture, scope, and triage**:
   - Keep the main session at architectural/coordinator altitude; whenever the host supports delegation **and higher-priority host/runtime instructions do not prohibit it**, delegate **all** repository edits (initial implementation, review-fix rounds, and post-review follow-up adjustments) to a **fresh** dev/fix subagent/worker.
   - Unless an explicit Section 1.4 exception applies, do **not** perform "quick inline fixes" in the main session—small edits easily snowball into multi-file rewrites and pollute coordinator context.
   - Include an explicit brief for every dev/fix dispatch: starting commit OID, owned files, invariants to preserve, `Non-Goals`, and exact targeted verification commands.
2. **Subagent execution boundary**:
   - Limit sandboxed dev/fix subagents to fast, sandbox-safe verification (e.g., unit tests, lint, doc checks).
   - Forbid running browser or host-privilege E2E checks inside a restricted sandbox; run browser/host-privilege E2E directly from the coordinator so sandboxed subagents do not hang silently.
3. **Strict dev-to-reviewer separation**:
   - Delegate independent read-only review separately from the dev worker.
   - **NEVER** allow the dev worker and reviewer to message each other directly; route every review dispatch, 4-state triage decision, and bounded rework brief exclusively through the coordinator.
4. **Allowed direct-edit exceptions**:
   - Edit directly in the main session **ONLY** for: (a) non-code coordinator state files (e.g., temporary review briefs/receipts), (b) hosts that genuinely lack subagent/delegation capability, or (c) higher-priority host/runtime rules that forbid delegating a bounded/small fix.
   - When a higher-priority host/runtime rule mandates an inline fix, obey that host rule, keep the inline edit strictly bounded, and disclose transparently in the handoff that the host restriction prevented strict delegation (just as any unavailable delegation or cross-provider review degradation must be reported honestly).
5. **Single-Coordinator Scheduling Adapter Resolution**:
   - Exactly one coordinator owns routing and runtime state per delivery; once a scheduling adapter is selected, do not duplicate dispatches or cross-route into another host's orchestrator.
   - Resolve scheduling in strict priority order:
     1. Higher-priority host and permission constraints;
     2. User's explicit adapter or baseline choice (if an explicitly requested adapter is uninstalled, lacks required runtime/tools, or fails session binding, explain why clearly and stop without silent fallback; if the user explicitly requests the generic baseline or default OS-sandbox review, honor it);
     3. An installed optional scheduling adapter that the user explicitly opted into via host or repository instructions **AND** that passes both **host-ownership** and **dispatch-availability** verification for the current session;
     4. Generic host delegation fallback (installing an optional adapter makes it available only; never auto-enable without explicit opt-in).
   - Keep three concerns independent: **host ownership** (who owns the session), **dispatch availability** (whether worker dispatch is currently reachable and bound for the target workspace), and **review channel** (`prod-gate/scripts/ext-review` with `os_readonly_sandbox` remains the default and composes directly with any scheduling adapter; lower-isolation `orchestrator_delegate_readonly` requires explicit policy opt-in and a verified receipt).

## 2. Automatic Phase Chaining

Before dispatching implementation on open-ended or visually/architecturally ambiguous requests without an existing L2 plan, align core direction and `Non-Goals` with the user in 3–5 concise bullets (or escalate to `prod-grill` if high-cost assumptions remain unresolved).

Once implementation passes its targeted tests, automatically chain the remaining stages in order without pausing to ask the user to invoke each skill manually:

1. **`prod-audit` (read-only blast-radius audit)**:
   - Surface real cross-module, persistence, security/isolation, rollback, and EGM doc-drift risks against `AGENTS.md` red lines.
   - If non-trivial defects are found, delegate a bounded fix to a fresh dev/fix worker before moving on.
2. **`prod-settle` (pre-approval L2→L1 settlement)**:
   - Preserve the verbatim L2 plan text and SHA-256 (or `BASE` Git ref) for `prod-gate` review BEFORE deleting the L2 file.
   - Settle durable contracts into L1 docs, delete the completed L2 plan and its `docs/README.md` entry into the candidate tree, and run the repository's declared doc/invariant gates.
3. **`prod-verify` (same-tree verification matrix)**:
   - Run the union of all matching rows in `docs/workflow.md` against the exact staged candidate tree (`TARGET_TREE`), clean up temporary artifacts, and record exact commands, exit codes, tree OID, achieved evidence levels, and unverified scope.
4. **`prod-gate` (independent read-only review + deterministic policy)**:
   - Pin immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`).
   - Run independent read-only external review via `prod-gate/scripts/ext-review` (`os_readonly_sandbox`, default) OR transparent orchestrator delegated review (`review_channel: "orchestrator_delegate"`, `isolation_level: "orchestrator_delegate_readonly"` with verified receipt and `inspection_evidence`), then evaluate deterministically with `prod-gate/scripts/delivery-policy evaluate`.
   - Apply Repro-Before-Patch 4-state triage, honor the hard 2-fix circuit breaker (`MAX_FIX_ROUNDS = 2`), and re-run same-tree `prod-verify` after any code or doc change before final approval.

**Post-`APPROVED` follow-up edit rule**: Any edit after `APPROVED` invalidates that approval. Follow `prod-gate` on the new tree.

## 3. Human Stop Points & Commit Authorization

Pause for human input **ONLY** on:
- Pre-implementation direction & `Non-Goals` alignment for open-ended or visually/architecturally ambiguous requests lacking an L2 plan (3–5 bullets, or `prod-grill` for unresolved high-cost assumptions).
- A tripped circuit breaker (`MAX_FIX_ROUNDS`, `SCOPE_CHURN_TRIGGER`, `REVERT_ON_REGRESSION`, or `REVIEWER_GAP`).
- Scope expansion outside agreed `Non-Goals` or an `UNVERIFIED_RISK_OR_TRADEOFF` requiring human risk-owner adjudication.
- The final ready-to-commit report (including explicit human authorization bound to `(intended_parent, authorized_tree)` outside automated approval if a post-`APPROVED` follow-up edit superseded `<old_tree>` without re-review, retaining `ESCALATED_TO_HUMAN` on the stale receipt; strictly obey commit/push authorization and never commit, push, tag, or release without explicit user approval).

Language: Reply in the user's language; match the target repository's existing documentation language.
