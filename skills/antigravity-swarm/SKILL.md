---
name: antigravity-swarm
description: >-
  Optional thin coordinator adapter mapping prod-skills' harness-agnostic
  delivery-gate onto Antigravity/T3 /swarm with strict dev-to-reviewer
  separation.
---

# Antigravity `/swarm` Coordinator Adapter

Thin harness adapter for Antigravity / T3 native `/swarm` sessions. All review triage, circuit breakers, outcome derivation, and same-tree commit rules are owned by `delivery-gate` (`skills/delivery-gate/SKILL.md`) — never duplicate or override them here.

## Topology Rules

1. **Coordinator owns architecture, scope, and triage**:
   - Record starting commit OID (`git rev-parse --verify 'HEAD^{commit}'`) and brief `@dev` worker(s) with explicit owned files, invariants, `DO NOT BUILD` negative constraints, and exact verification commands.
   - Use `workspace: "share"` only when parallel slices can be verified independently end-to-end.
2. **Strict zero dev-to-reviewer direct loops**:
   - Spawn a lightweight read-only `@reviewer` proxy worker (`workspace: "inherit"`) whose sole job is invoking the installed `delivery-gate/scripts/ext-review` binary and posting verbatim receipts back to `@coordinator`.
   - **NEVER** allow `@dev` and `@reviewer` to message each other directly; all dispatches, 4-state triage decisions, and bounded rework flow exclusively through `@coordinator`.
3. **Closeout**:
   - Run `egm-settle` into the candidate tree before final `delivery-gate` review and same-tree `verify-by-matrix`.
   - Evaluate final outcome via `delivery-gate/scripts/delivery-policy`, kill finished workers cleanly, and verify `HEAD^` / `HEAD^{tree}` after authorized commit.

Language: Reply in the user's language; match the target repository's existing documentation language.
