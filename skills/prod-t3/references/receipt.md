# From a T3 Code `delegate_task` Review to `prod-gate`

Keep the raw T3 delegate metadata, review brief, verbatim review output, and gate results together outside the repository (never committed). Match the exact child thread/task reference (`delegate_ref`), `reviewer_provider`, and `reviewer_model` observed from T3 child thread readback for the completed `delegate_task(role: "review")` run. `reviewer_model` MUST record verified **actual executed-model evidence** (`executedModel` from T3 child thread readback). Missing or ambiguous `executedModel` evidence MUST be treated as a `REVIEWER_GAP` (recorded in `gate_failures` before `delivery-policy` evaluation) and **NEVER** substituted with the requested `model` parameter.

## Raw-Byte Digest & Output Verification

1. **Brief digest (`request_sha256`)**: Write the exact review brief outside the checkout and compute its UTF-8 SHA-256 (`expected_request_sha256`). Pass those exact bytes as the review brief (`task`) to `delegate_task(role: "review")` and record the verified digest as `request_sha256` in `receipt.json` (must match `expected_request_sha256` in `delivery-record.json` byte-for-byte). When verifying the dispatched brief against T3 child thread readback, note that T3 may prepend a fixed role prefix to the child thread's `user_message`, while the original `task` brief body remains byte-for-byte identical to the hashed brief (`request_sha256`).
2. **Verbatim output (`output_file` + `output_sha256`)**: Save the reviewer's complete verbatim review text as UTF-8 bytes into a regular, non-symlink file outside the repository, preserving formatting, line endings, and trailing newline, and compute its SHA-256 as `output_sha256`.
3. **Format & inspection evidence**: Line 1 must be `Verdict: LGTM` or `Verdict: Changes Requested`, followed by substantive review of the pinned scope. For findings, use one canonical line per item, e.g. `- [F1] [P1] <path and evidence>`. Populate `inspection_evidence` (`files_inspected` and/or `commands_run`) with at least one verified non-empty entry; bare one-line verdicts fail closed.
4. **Unchanged tree (`working_tree_unchanged`)**: Re-verify after the review finishes that `git write-tree == TARGET_TREE` and the working tree matches the pre-review snapshot; set `working_tree_unchanged: true` only when verified.

## Receipt Schema

Populate this receipt shape strictly from verified evidence (`LGTM` illustrates the field type; `verdict` must match the saved output):

```json
{
  "review_channel": "orchestrator_delegate",
  "isolation_level": "orchestrator_delegate_readonly",
  "status": "ok",
  "verdict": "LGTM",
  "round": 1,
  "review_base": "<BASE>",
  "review_tree": "<TARGET_TREE>",
  "request_sha256": "<64-hex SHA-256 of exact review brief bytes>",
  "delegate_ref": "<T3 child thread/task ref>",
  "reviewer_provider": "<observed providerInstanceId>",
  "reviewer_model": "<actual executedModel from T3 thread readback; never requested model>",
  "output_file": "<absolute path to saved review bytes>",
  "output_sha256": "<64-hex SHA-256 of saved review bytes>",
  "working_tree_unchanged": true,
  "inspection_evidence": {
    "files_inspected": ["<reviewed path>"],
    "commands_run": ["<actual read-only command>"]
  },
  "gate_failures": []
}
```

## Delivery Policy Evaluation

Use `prod-gate`'s delivery record (`delivery-record.json`) with `final_base`, `final_tree`, and `expected_request_sha256` set from the coordinator's pinned OIDs and pre-dispatch brief digest. Carry forward each round, `fix_attempts_used`, and all `triage_items` with original finding IDs and severities. In `gates.json`, set `tree` to the tested OID, `passed` from actual verification matrix results, and `execution_input_verified` from an isolated checkout or proven zero-diff working tree. If any evidence (including `executedModel`) is missing, ambiguous, or mismatched, record the `REVIEWER_GAP` in `gate_failures` before `delivery-policy` evaluation and stop automatic approval.

For this verified delegate channel only, locate `<prod-gate-dir>` from the installed `prod-gate/SKILL.md` and run:

```text
"<prod-gate-dir>/scripts/delivery-policy" evaluate --record "<delivery-record.json>" --receipt "<receipt.json>" --gates "<gates.json>" --min-isolation orchestrator_delegate_readonly
```

Report the evaluator's outcome, blockers, and transparency advisory honestly. Delegated read-only review relies on delegate instructions and coordinator verification; it provides lower isolation than the default `os_readonly_sandbox` (`prod-gate/scripts/ext-review`).
