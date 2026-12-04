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
   - Keep the main session at architectural/coordinator altitude rather than doing bulk code edits inline.
   - Delegate implementation to a dev subagent/worker with an explicit brief: starting commit OID, owned files, invariants to preserve, `Non-Goals`, and exact targeted verification commands.
2. **Strict dev-to-reviewer separation**:
   - Delegate independent read-only review separately from the dev worker.
   - **NEVER** allow the dev worker and reviewer to message each other directly; route every review dispatch, 4-state triage decision, and bounded rework brief exclusively through the coordinator.
3. **Allowed direct-edit exceptions**:
   - Edit directly in the main session ONLY for tiny Level 0 changes (e.g., typo/comment/one-line config) or when the host environment has no subagent/delegation capability.
   - Whenever delegation or cross-provider review is unavailable and you degrade to a lower isolation mode, report the degradation honestly.

## 2. Automatic Phase Chaining

Once implementation passes its targeted tests, automatically chain the remaining stages in order without pausing to ask the user to invoke each skill manually:

1. **`prod-audit` (read-only blast-radius audit)**:
   - Surface real cross-module, persistence, security/isolation, rollback, and EGM doc-drift risks against `AGENTS.md` red lines.
   - If non-trivial defects are found, delegate a bounded fix back to the dev worker before moving on.
2. **`prod-settle` (pre-approval L2→L1 settlement)**:
   - Preserve the verbatim L2 plan text and SHA-256 (or `BASE` Git ref) for `prod-gate` review BEFORE deleting the L2 file.
   - Settle durable contracts into L1 docs, delete the completed L2 plan and its `docs/README.md` entry into the candidate tree, and run the repository's declared doc/invariant gates.
3. **`prod-verify` (same-tree verification matrix)**:
   - Run the union of all matching rows in `docs/workflow.md` against the exact staged candidate tree (`TARGET_TREE`), clean up temporary artifacts, and record exact commands, exit codes, tree OID, achieved evidence levels, and unverified scope.
4. **`prod-gate` (independent read-only review + deterministic policy)**:
   - Pin immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`).
   - Run independent read-only external review via `prod-gate/scripts/ext-review` (`os_readonly_sandbox`, default) OR transparent orchestrator delegated review (`review_channel: "orchestrator_delegate"`, `isolation_level: "orchestrator_delegate_readonly"` with verified receipt and `inspection_evidence`), then evaluate deterministically with `prod-gate/scripts/delivery-policy evaluate`.
   - Apply Repro-Before-Patch 4-state triage, honor the hard 2-fix circuit breaker (`MAX_FIX_ROUNDS = 2`), and re-run same-tree `prod-verify` after any code or doc change before final approval.

## 3. Human Stop Points & Commit Authorization

Pause for human input **ONLY** on:
- A tripped circuit breaker (`MAX_FIX_ROUNDS`, `SCOPE_CHURN_TRIGGER`, `REVERT_ON_REGRESSION`, or `REVIEWER_GAP`).
- Scope expansion outside agreed `Non-Goals` or an `UNVERIFIED_RISK_OR_TRADEOFF` requiring human risk-owner adjudication.
- The final ready-to-commit report (strictly obey commit/push authorization; never commit, push, tag, or release without explicit user approval).

Language: Reply in the user's language; match the target repository's existing documentation language.
