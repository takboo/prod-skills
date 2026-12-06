---
name: prod-gate
description: >-
  Gate non-trivial deliveries using immutable BASE+TARGET_TREE read-only
  external review (scripts/ext-review), Repro-Before-Patch 4-state triage,
  2-fix circuit breaking, deterministic 3-outcome evaluation
  (scripts/delivery-policy), and pre/post-commit Git tree verification.
---

# Delivery Gate

Read `AGENTS.md`, `docs/workflow.md`, and the preserved L2 Contract + `Non-Goals` (from `BASE` or pre-`prod-settle` snapshot) first. All scripts below live inside **this skill's `scripts/` directory**:
- `scripts/ext-review` — read-only external review runner + immutable receipt store (`run` / `status` / `cancel`).
- `scripts/delivery-policy` — deterministic outcome evaluator (`evaluate`).

## 1. Snapshot Pinning & Review Execution

1. Stage the settled candidate tree (including `prod-settle` changes) without touching unrelated work. Capture full OIDs: `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`).
   - When an existing acceptance check or its execution path changes, ask in the brief for either channel, “Which violation of the current contract would the suite catch at `BASE` but miss at `TARGET_TREE`?” Trace the affected entry points and assertions to identify the candidate check that still catches the violation or show how it escapes. If execution is needed, compare the old and candidate checks against the same implementation with the same fault. For an intentional contract change, cite the approved requirement and the candidate test for the new expectation.
2. Choose one of the two supported independent read-only review channels:
   - **Default — CLI sandbox (`review_channel: "ext_review_cli"`, `isolation_level: "os_readonly_sandbox"`)**:
     Run `scripts/ext-review run --session <id> --cwd <repo-root> --req <req.md> --review-base <BASE> --review-tree <TARGET_TREE> --require-verdict --min-isolation os_readonly_sandbox`, then evaluate with the default `--min-isolation os_readonly_sandbox`.
   - **Transparent orchestrator delegate (`review_channel: "orchestrator_delegate"`, `isolation_level: "orchestrator_delegate_readonly"`)**:
     When running inside an orchestrator host (such as T3 Code) and prioritizing live UI visibility, dispatch a cross-provider read-only review delegate against the exact `BASE` + `TARGET_TREE` and brief (`request_sha256`), verify the working tree is unchanged (`working_tree_unchanged: true`), hash the saved review output (`output_file` + `output_sha256` with `Verdict: <verdict>` on line 1 and substantive body below), record `delegate_ref`, `reviewer_provider`, `reviewer_model`, and structured `inspection_evidence` (`files_inspected` / `commands_run`), and evaluate with `scripts/delivery-policy evaluate --min-isolation orchestrator_delegate_readonly`. Always report the lower isolation level and transparency advisory honestly.
3. Never fabricate `Verdict: LGTM` or substitute author self-review when external review fails or is unavailable (`REVIEWER_GAP` → stop and escalate).

## 2. Repro-Before-Patch 4-State Triage (`delivery-record.json`)

Maintain ONE non-committed record file (`delivery-record.json`) in the review state directory recording each round's `(round, base, tree, receipt_ref, fix_attempts_used, gross_fix_churn_loc, triage_items[], final_gate_results)`.

When a receipt returns `Verdict: Changes Requested`, record EVERY finding with its immutable `finding_id` and `original_severity` (`P0`/`P1`/`P2`/`Question`):
- **`PROVEN_BUG`**: violates a contract, security red line, or data invariant with a failing repro test, exact reachable call-trace, or synthetic counterexample → fix minimally (`prod-repro`, preferring delete/narrow over adding guards).
- **`DISPROVEN_OR_OUT_OF_SCOPE`**: backed by verifiable evidence on the candidate snapshot (blocking guard `file:line`, or L2 `Non-Goals` clause that does NOT violate existing contracts or `AGENTS.md` red lines) → do NOT edit code; record counter-evidence.
- **`UNVERIFIED_RISK_OR_TRADEOFF`**: neither reproducible nor disprovable due to missing environment, OR a genuine contract/architecture tradeoff → do NOT auto-waive or edit silently; escalate to human.
- **`NIT_OR_STYLE`**: subjective preference / non-contract style → defer/ignore without expanding scope.

**Mandatory original-severity rule**: ANY unpatched finding with `original_severity` in `{P0, P1}` — regardless of whether it was reclassified as `DISPROVEN_OR_OUT_OF_SCOPE` or `NIT_OR_STYLE` — MUST receive explicit external reviewer closure on follow-up OR a recorded human risk-owner sign-off bound to `(finding_id, final_tree, signer, timestamp, rationale)`.

## 3. Follow-Up Rounds (`R(k)`) & Hard Circuit Breakers

1. **Dynamic `R(k)` binding**: Each follow-up round binds `(prior_valid_round, prior_tree, current_base, current_tree, all_open_items)`, inspects `prior_tree..current_tree` plus affected behavior/callers, and requires itemized status (`Resolved` / `Still Open` / `Disagree (with evidence)`) for every item in `all_open_items` (open `PROVEN_BUG`s, unclosed original `P0`/`P1` items, and fix regressions).
2. **Base drift**: If `current_base != prior_base` or prior delta coverage cannot be reused, run a full diff review (`current_base..current_tree`) while **preserving `fix_attempts_used`** (never reset budget).
3. **Hard breakers**:
   - **`MAX_FIX_ROUNDS = 2`**: Check budget *before* starting a fix; increment `fix_attempts_used` as soon as a fix starts (preserved across reverts, session resets, and reruns). If verification after the 2nd fix attempt still has any blocking item → immediately escalate (`ESCALATED_TO_HUMAN`), never start a 3rd automated fix.
   - **`SCOPE_CHURN_TRIGGER`**: Cumulative non-test gross added/modified lines across review fixes `> 150` → pause for human scope review (percentage growth is advisory only).
   - **`REVERT_ON_REGRESSION`**: If a fix breaks existing tests or introduces a new `P0`, revert the fix attempt (preserving count) and re-diagnose; 2 consecutive regressions → `ESCALATED_TO_HUMAN`.

## 4. Deterministic 3-Outcome Evaluation & Same-Tree Commit

Run `scripts/delivery-policy evaluate --record <delivery-record.json> --receipt <receipt.json> --gates <gates.json>` (adding `--min-isolation orchestrator_delegate_readonly` only when evaluating a verified `orchestrator_delegate` receipt):
1. **Priority 1 — `ESCALATED_TO_HUMAN`**: Any breaker tripped, `REVIEWER_GAP` (including `dry_run`/error/null verdict, mismatched base/tree/hash/isolation, `Changes Requested` with 0 parsed findings, or any parsed finding omitted from `delivery-record.json`), any open `PROVEN_BUG` (even if final verdict is `LGTM`), any `UNVERIFIED_RISK_OR_TRADEOFF`, any unclosed & unsigned original `P0`/`P1`, or missing/failed same-tree gate results.
2. **Priority 2 — `APPROVED`**: Priority 1 false + valid `LGTM` + zero remaining open/waived items + same-tree gates passed.
3. **Priority 3 — `APPROVED_WITH_LOGGED_WAIVERS`**: Priority 1 false + `>= 1` remaining unpatched/waived item (all strictly low-risk evidenced or human-signed-off for `final_tree`) + same-tree gates passed.
4. **Fallback (`else`)**: `ESCALATED_TO_HUMAN`.

Before committing (when authorized): verify `HEAD == intended_parent` and `git write-tree == approved_tree`. After committing: verify `git --no-replace-objects rev-parse 'HEAD^' 'HEAD^{tree}'` matches `(intended_parent, approved_tree)`. Never push, tag, or release without explicit user approval.

**Post-`APPROVED` human-exception rule (outside automated approval)**: If a follow-up edit changes the tree after `APPROVED`, the stale receipt deterministically evaluates to `ESCALATED_TO_HUMAN` (`review_tree != final_tree`). Committing without re-review requires retaining that `ESCALATED_TO_HUMAN` status, recording explicit human authorization bound to `(intended_parent, authorized_tree)` together with the exact `<old_tree>..<authorized_tree>` delta and verification results on `authorized_tree`, and verifying `HEAD == intended_parent` and `git write-tree == authorized_tree` before commit plus `git --no-replace-objects rev-parse 'HEAD^' 'HEAD^{tree}'` matching `(intended_parent, authorized_tree)` after commit.

Language: Reply in the user's language; match the target repository's existing documentation language.
