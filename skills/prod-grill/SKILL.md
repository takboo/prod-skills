---
name: prod-grill
description: >-
  Run a codebase-grounded requirements interview (grill-me), gate unverified
  external assumptions behind a feasibility probe handoff.json (Gate A),
  produce a 5-section ephemeral EGM L2 plan with binding Non-Goals (Gate B),
  and run a conditional 1-round red-team plan review for high-cost unresolved
  assumptions.
---

# Grill to Plan

Use this skill for **Level 2** changes: cross-module interface changes, persistent schema migrations, new external/hardware integrations, or high-security-risk work. Skip for Level 0 single bugs (`prod-repro`) and Level 1 small single-module tweaks (≤ 150 lines, aligned in chat without an L2 file).

## Step 1: Ground in L1 Reality (Read-Only)

Read `AGENTS.md`, `docs/README.md`, `docs/workflow.md`, `docs/backlog.md`, and affected module `README.md` / interface files **before** asking a single question. Never ask the user about facts already settled in the codebase.

## Step 2: Structured Interview (`grill-me`)

Resolve only genuinely open branches of the design tree:
1. User/caller-observable contract (actors, preconditions, success output, and explicit failure UX).
2. **Explicit Non-Goals & architecture boundaries** (what will NOT be built, plus forbidden new state, APIs, caches, or dependencies — binding during later review, though Non-Goals can never override existing contracts or `AGENTS.md` security red lines).
3. Blast radius (touched persistent tables, security/isolation guards, cross-repo boundaries).
4. New verification matrix commands & required evidence levels (when introducing a new change surface).
5. Unverified external assumptions (new hardware/infra, third-party APIs, licensing walls, cold-boot timing, rollback behavior).

## Step 2b — Gate A: Feasibility Probe Verification (Mandatory ONLY When Unverified External Assumptions Exist)

If Step 2 exposes unverified external assumptions, **block L2 authoring and product coding** until a probe produces a read-only `handoff.json` containing:
`probe_id`, `plan_slug`, `verified_at`, `valid_until`, `environment`, `assumptions_tested` (`assumption_id`, `claim`, `result`, `evidence`), `hard_constraints_discovered`, and `go_no_go`.

Unlock Step 3 **only** when the plan owner verifies ALL five conditions:
1. `plan_slug` matches the target plan slug.
2. Every Step-2 assumption ID **and its actual claim text** has a `result == "pass"` entry with reproducible evidence (command + exit code / observation).
3. `environment` matches the target test/deployment environment.
4. `verified_at <= now <= valid_until` (fresh and not future-dated).
5. `go_no_go == "go"`.

On `no_go`, partial coverage, claim drift, missing evidence, or expiry: remain blocked and return to Step 2.

## Step 3 — Gate B: Author EGM L2 Plan (Always Mandatory for Level 2)

1. Load `assets/plan-L2.md.tmpl` from **this skill's own directory** and write `docs/plans/<kebab-slug>.md` using its fixed 5-section structure:
   1. Goal & User-Observable Contract
   2. Explicit Non-Goals & Architecture Boundaries
   3. Affected L1 Authority & Probe Status
   4. Vertical TDD Slices (each with its first failing behavioral test)
   5. Verification Matrix Mapping & Pre-Review Commands (including any newly added surface commands and target evidence level)
2. Fold every `hard_constraints_discovered` item (if Gate A ran) into Sections 1 and 2.
3. Register the active plan in `docs/README.md`. Never fabricate target dates.
4. **Keep the active L2 plan (`docs/plans/<kebab-slug>.md`) intact during implementation** until post-audit settlement (`prod-settle`).

## Step 3b — Conditional Red-Team Plan Review (Risk- and Evidence-Gated, Max 1 Round)

1. **Decide escalation on risk and evidence** — heuristics like "3+ modules" are **advisory hints rather than rigid thresholds**. Trigger a red-team plan review only when **high-cost unresolved assumptions** remain (e.g., irreversible schema or data migrations, security or isolation boundary shifts, costly rollback paths, or unvalidated cross-boundary interactions).
2. **Hard cap: 1 round** of independent read-only review against the authored L2 plan (`docs/plans/<kebab-slug>.md`) and affected L1 authority/interfaces:
   - Fold proven constraints, missing rollback invariants, or edge-case gaps into the L2 plan.
   - If an unverified external assumption surfaces, pause and return to Step 2 / Step 2b (Gate A probe) before coding.
   - Reject out-of-scope expansion using the plan's binding `Non-Goals`.
3. Product coding unlocks only after Gate B (and conditional Step 3b, when triggered) is complete.

Language: Reply in the user's language; match the target repository's existing documentation language.
