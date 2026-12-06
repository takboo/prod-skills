---
name: prod-repro
description: >-
  Reproduce code defects and checker misses before editing, escalate
  conditionally to third-party discriminating-experiment diagnosis, honor
  diagnosis-only stop boundaries, apply minimal root-cause fixes without
  stacking patches on falsified guesses, and select targeted regression or
  invariant coverage.
---

# Repro-First Bugfix

Read the repository's `AGENTS.md` and `docs/workflow.md` first; repo-local red lines take precedence.

## Steps

1. **Prove the failure before editing**:
   - **Code defect**: inspect source, callers, and logs read-only, then run a failing behavioral test or minimal runtime reproduction when available. When execution is unavailable and fixing is authorized, a minimal edit may proceed only if a concrete input, its specified expected behavior, and the complete reachable code path uniquely demonstrate the discrepancy without relying on any unverified environment assumption. Record that counterexample and the missing runtime verification. If attribution remains uncertain, stop before editing and identify the evidence needed.
   - **Checker / linter miss**: build a minimal negative fixture that demonstrates the missed violation.
   - **Documentation inaccuracy**: verify the conflicting claim against current source code, contract status, and link target.
2. **Conditional second-opinion diagnosis (risk- and evidence-gated)**:
   - Decide escalation based on **risk and evidence** — heuristics like "2 falsified hypotheses" are **advisory hints rather than rigid thresholds**. Escalate to an independent read-only third-party diagnosis only when material root-cause uncertainty remains that a discriminating experiment could resolve (for example, competing plausible root causes persist, failures are non-deterministic, or production-data/security blast radius makes acting on unconfirmed attribution costly — including after earlier hypotheses were falsified without yet confirming the cause). Skip escalation once verified evidence uniquely confirms the root cause.
   - Scope the second opinion strictly to **discriminating experiments between candidate root causes** (never speculative patches). Run the discriminating experiment and confirm the root cause before editing code.
3. **Honor the diagnosis-only stop boundary**:
   - When a request authorizes diagnosis/localization only (without fix authorization), deliver verified reproduction evidence, root-cause conclusions, and recommended next steps, and **stop strictly at the diagnosis boundary without modifying production code**.
4. **Fix the root cause with minimal attack surface** *(only when fixing is authorized)*:
   - Reuse existing guards and prefer deleting or narrowing broken branches over layering new sub-state machines or caches.
   - Review and justify large diffs rather than compressing identifiers or statements to shave lines.
   - **Revert on falsification**: if a hypothesis fails, revert speculative edits completely before trying another approach — never stack patches on top of failed guesses.
5. **Verify the fix**:
   - Re-run the original failing repro and confirm it turns green (when runtime execution is unavailable, do not claim a green check — report the unexecuted repro and verification matrix checks honestly as unverified scope).
   - If the fix removes, replaces, or relaxes an existing acceptance check, or changes the entry point it exercises, identify the behavior it protected. For an intentional contract change, cite the approved requirement and the test for the new expectation. For each regression the suite must still catch, cite the candidate check when equivalence is clear from the diff. Otherwise, retain the original check in the suite or record commands and results showing that both checks pass with the fix and both fail for the intended reason when only the old fault is reintroduced. Report any unverified result.
   - Run all applicable verification matrix checks from `docs/workflow.md` that can execute in the current environment, and disclose any unexecuted checks explicitly.
6. **Guard repeatable failure modes**:
   - Keep a compact behavioral regression test for code defects.
   - When a defect represents a universal mechanical invariant, graduate it into the repo's invariant checker with paired negative and positive fixtures.

Language: Reply in the user's language; match the target repository's existing documentation language.
