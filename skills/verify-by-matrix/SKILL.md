---
name: verify-by-matrix
description: >-
  Run the union of change-scoped verification checks defined in docs/workflow.md
  against the exact candidate Git tree, clean up test artifacts, and report
  real exit codes, tree OID, achieved evidence levels, and unverified gaps.
---

# Verify by Matrix

Read `AGENTS.md`, `docs/workflow.md`, any active `docs/plans/<slug>.md` (Section 5 pre-settlement commands), and pinned runtime configs (e.g., `mise.toml`) first. Never treat builds, typechecks, or mocked tests as proof of real UI, container, or external infrastructure behavior.

## Steps

1. **Match every affected surface**:
   - Trace changed files, callers, and observable behavior across all rows of the verification matrix in `docs/workflow.md` (plus any pre-settlement Section 5 commands in an active L2 plan) and take the **union** of required checks.
2. **Enforce same-tree execution input**:
   - Before final verification of a staged candidate tree `final_tree`: either verify the working tree has zero unstaged or untracked differences from the staged index (`git diff` empty and no untracked files affecting inputs), **or** run all verification commands inside an isolated checkout of the exact `final_tree`. Never let an unstaged fix mask a defect in the staged tree.
3. **Run real commands through the pinned runtime**:
   - Prefer pinned runtime entrypoints (e.g., `mise run ...`) when present.
   - For public AI/Agent-facing tool or API contracts, include zero-prior black-box checks with realistic cold-boot / readiness delay windows rather than instant-ready mocks.
4. **Clean up temporary resources**:
   - Remove temporary containers, images, or synthetic databases created during verification.
5. **Report honest evidence**:
   - State: candidate `final_tree` OID, working-tree equality or isolated-checkout proof, exact commands executed, real exit codes, achieved evidence level (`Local Behavioral` / `Browser E2E` / `Real Integration` / `Human Acceptance`), and explicit unverified scope.

Language: Reply in the user's language; match the target repository's existing documentation language.
