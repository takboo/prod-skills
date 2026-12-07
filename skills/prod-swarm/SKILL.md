---
name: prod-swarm
description: >-
  Opt-in coordinator adapter mapping prod-skills onto standalone Antigravity App
  and standalone agy CLI native Swarm (never Orca-owned or T3-owned sessions),
  with strict dev-to-reviewer separation and prod-gate review boundary.
---

# Standalone Antigravity Native Swarm Adapter

Opt-in thin coordinator adapter for **standalone Antigravity App** and **standalone `agy` CLI** native Swarm sessions. Read repository instructions and the installed `prod-ship` and `prod-gate` skills; all delivery phases, review triage, circuit breakers, outcome derivation, and same-tree commit rules are owned by `prod-ship` and `prod-gate` — never duplicate or override them here. Installing `prod-swarm` makes it available only — never auto-activate merely because installed.

## 1. Activation, Host Ownership & Dispatch Availability

Activate `prod-swarm` **ONLY** when:
- **Priority 2**: the user explicitly invokes `/swarm` or `prod-swarm` inside a verified standalone Antigravity session, **OR**
- **Priority 3**: the user explicitly enabled `prod-swarm` in host or repository instructions **AND** both checks below succeed for the current session.

Keep **host ownership**, **dispatch availability**, and **review channel** strictly independent:

1. **Host Ownership (standalone Antigravity ONLY)**:
   - Require a standalone Antigravity App or standalone `agy` CLI session with native `swarm` tool access.
   - **NEVER** activate inside an Orca-owned session (`ORCA_STRUCTURED_SESSION=1` / active Orca session) or a T3-owned session (including when running the Antigravity provider inside T3 Code).
2. **Dispatch Availability**:
   - Confirm the native `swarm` tool is available in the current session.
   - Never equate reading `prod-swarm` with an active Swarm; a Swarm is active only after confirmed `swarm` tool execution (`swarm(action="title", ...)` / `swarm(action="add", ...)`).
   - If `/swarm` or `prod-swarm` was explicitly requested (Priority 2) inside an Orca-owned or T3-owned session, or when the `swarm` tool is unavailable, explain why clearly and stop without silent fallback.
   - If opt-in auto-routing (Priority 3) fails verification, fall back cleanly to generic `prod-ship` without cross-routing.

## 2. Native Swarm Lifecycle & Topology Rules

Once `prod-swarm` is active, a single `@coordinator` owns routing and runtime state — prevent duplicate dispatches or cross-host misrouting:

1. **Explicit `/swarm` and skill-initiated native Swarm**:
   - Preserve explicit `/swarm` sessions AND support starting a native Swarm from ordinary delivery prompts when opted in: call `swarm(action="title", ...)` to name the Swarm and `swarm(action="add", ...)` to spawn workers.
   - When `swarm_pane` is available, load it before briefing workers so `.system_generated/swarm/plan.json` is kept up to date and `open_board` is surfaced cleanly.
2. **Coordinator owns architecture, scope, and triage**:
   - Record starting commit OID (`git rev-parse --verify 'HEAD^{commit}'`) and brief `@dev` worker(s) with explicit owned files, invariants, `Non-Goals` (`DO NOT BUILD`), and exact targeted verification commands.
   - Use `workspace: "share"` only when parallel slices can be verified independently end-to-end.
3. **Strict dev-to-reviewer separation & independent review channel**:
   - Swarm's default `@verifier` may assist internal integration checks, but **never** replaces final `prod-gate` independent review.
   - Final review goes strictly through `@coordinator` bound to immutable `BASE` + `TARGET_TREE` via `prod-gate/scripts/ext-review` (`os_readonly_sandbox`, default): either invoke `ext-review` directly from `@coordinator` or via a lightweight read-only `@reviewer` proxy worker (`workspace: "inherit"`) whose sole job is running `prod-gate/scripts/ext-review` and posting verbatim receipts back to `@coordinator`.
   - **NEVER** allow `@dev` and `@reviewer` to message each other directly; all dispatches, 4-state triage decisions, and bounded rework flow exclusively through `@coordinator`.
4. **Closeout**:
   - Chain `prod-audit` → `prod-settle` (into the candidate tree) → same-tree `prod-verify` → final `prod-gate` review.
   - Evaluate final outcome via `prod-gate/scripts/delivery-policy`, clean up finished workers with `swarm(action="kill", ...)` after landing/verifying their work, and verify `HEAD^` / `HEAD^{tree}` after authorized commit.

Language: Reply in the user's language; match the target repository's existing documentation language.
