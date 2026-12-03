---
name: repro-first-bugfix
description: >-
  Reproduce code defects and checker misses before editing, apply minimal
  root-cause fixes without stacking patches on falsified guesses, and select
  targeted regression or invariant coverage.
---

# Repro-First Bugfix

Read the repository's `AGENTS.md` and `docs/workflow.md` first; repo-local red lines take precedence.

## Steps

1. **Prove the failure before editing**:
   - **Code defect**: inspect source, callers, and logs read-only, then run a failing behavioral test or minimal runtime reproduction.
   - **Checker / linter miss**: build a minimal negative fixture that demonstrates the missed violation.
   - **Documentation inaccuracy**: verify the conflicting claim against current source code, contract status, and link target.
2. **Fix the root cause with minimal attack surface**:
   - Reuse existing guards and prefer deleting or narrowing broken branches over layering new sub-state machines or caches.
   - Review and justify large diffs rather than compressing identifiers or statements to shave lines.
   - **Revert on falsification**: if a hypothesis fails, revert speculative edits completely before trying another approach — never stack patches on top of failed guesses.
3. **Verify the fix**:
   - Re-run the original failing repro and confirm it turns green.
   - Run all applicable verification matrix checks from `docs/workflow.md`.
4. **Guard repeatable failure modes**:
   - Keep a compact behavioral regression test for code defects.
   - When a defect represents a universal mechanical invariant, graduate it into the repo's invariant checker with paired negative and positive fixtures.

Language: Reply in the user's language; match the target repository's existing documentation language.
