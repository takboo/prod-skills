---
name: prod-settle
description: >-
  Settle completed L2 plan contracts into L1 EGM docs, delete the L2 plan and
  index entry into the candidate tree before final prod-gate review, audit
  L3 RFCs, graduate recurring bugs into executable invariants, and run enabled
  repo doc/invariant gates.
---

# EGM Settle (Pre-Approval Settlement & Code-as-Memory)

Run this skill **after** implementation and `prod-audit`, and **before** final `prod-gate` review and `prod-verify` — so all doc settlements, L2 deletions, and new invariant rules land inside the exact reviewed `TARGET_TREE` (preserving `HEAD^{tree} == approved_tree`).

## Steps

1. **Preserve L2 review evidence first**:
   - Before deleting `docs/plans/<slug>.md`, capture its verbatim text and SHA-256 (or its Git object ref in `BASE`) for the `prod-gate` review brief so the external reviewer can check implementation against the agreed Contract and `Non-Goals`.
2. **Settle L2 → L1 and delete L2**:
   - Move durable contracts, runtime parameters, and new verification matrix rows into affected `src/*/README.md`, `docs/workflow.md`, and `docs/runbooks/`.
   - Remove `docs/plans/<slug>.md` and its active entry in `docs/README.md` in the same candidate tree.
   - Never leave completed L2 plans or chronological changelogs in the working tree.
3. **Audit L3 exploratory RFCs**:
   - Check affected `docs/design/rfc-*.md` files: if adopted into L1 or retired per their retirement rule, delete the RFC and clean up all index references in the same commit.
4. **Graduate repeatable defects (`Code is Memory`)**:
   - If this delivery exposed a mechanical bug class or recurring review blocker, add a targeted rule plus paired positive and negative fixtures to the repository's invariant suite (never hardcode noisy one-off heuristics).
5. **Run only declared active gates**:
   - Execute the doc and invariant checks actually declared in `docs/workflow.md` (do not run optional AST scripts that the repository did not enable).

## Prohibitions

- **NEVER** run `prod-settle` *after* `prod-gate` approves a tree without re-running delta review and verification on the updated tree — unless the user explicitly authorizes a post-`APPROVED` exception bound to `(intended_parent, authorized_tree)` outside automated approval per `prod-gate` (retaining the `ESCALATED_TO_HUMAN` policy status on the superseded receipt).

Language: Reply in the user's language; match the target repository's existing documentation language.
