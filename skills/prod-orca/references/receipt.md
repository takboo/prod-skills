# From an Orca review to prod-gate

Keep the raw Orca records, brief, output and gate results together outside the repository. Match the exact Run, Task, Dispatch and assignee to a completed review. Retain the actual provider/model evidence (a requested model or agent label alone is insufficient), launch surface (chat or terminal), terminal Task outcome and the inspected paths or commands tied to that review.

**Strict Task spec byte-digest binding (`--spec-file`)**: Pass the exact review brief file directly to the Orca Task via `--spec-file <brief.md>`. The SHA-256 of the stored Orca Task spec's exact UTF-8 bytes MUST equal both `expected_request_sha256` (in `delivery-record.json`) and `request_sha256` (in `receipt.json`) byte-for-byte. Never substitute a wrapper spec that references an external brief file whose digest differs from the stored Task spec.

Extract the complete review from its structured message body as UTF-8 bytes, or preserve the original file named by the matching worker's structured report and verify its digest against the digest returned by that worker. Keep formatting, line endings and trailing newline intact. Use a regular, non-symlink file. Line 1 must be `Verdict: LGTM` or `Verdict: Changes Requested`, followed by substantive review of the named scope. For findings use one canonical line per item, e.g. `- [F1] [P1] <path and evidence>`. Retain the structured source separately so the output and inspection evidence can be traced back to the reviewer.

Populate this receipt shape only from verified evidence. Here `LGTM` illustrates the field type and the verdict must match the saved output. Use the current round and actual gate failures.

```json
{
  "review_channel": "orchestrator_delegate",
  "isolation_level": "orchestrator_delegate_readonly",
  "status": "ok",
  "verdict": "LGTM",
  "round": 1,
  "review_base": "<BASE>",
  "review_tree": "<TARGET_TREE>",
  "request_sha256": "<64-hex SHA-256 of stored Task spec UTF-8 bytes>",
  "delegate_ref": "run:<run-id> task:<task-id> dispatch:<dispatch-id> assignee:<handle>",
  "reviewer_provider": "<observed provider>",
  "reviewer_model": "<observed model>",
  "output_file": "<absolute path to saved review>",
  "output_sha256": "<64-hex SHA-256 of saved review bytes>",
  "working_tree_unchanged": true,
  "inspection_evidence": {
    "files_inspected": ["<reviewed path>"],
    "commands_run": ["<actual read-only command>"]
  },
  "gate_failures": []
}
```

Use `prod-gate`'s existing delivery record. Set `final_base`, `final_tree` and `expected_request_sha256` from the coordinator's pinned OIDs and pre-dispatch brief digest (which must match the stored Orca Task spec UTF-8 bytes SHA-256). Carry forward each round, fix counters and all `triage_items` with original finding IDs and severities. In the gates input, set `tree` to the tested OID, `passed` from the actual matrix results and `execution_input_verified` from the isolated checkout or proven zero-diff working tree. Retain the commands and exit codes. If evidence is missing or any digest mismatches, record the gap in `gate_failures` and stop automatic approval.

For this verified delegate channel only, locate `<prod-gate-dir>` from the installed `prod-gate/SKILL.md` and run its evaluator.

```text
"<prod-gate-dir>/scripts/delivery-policy" evaluate --record "<delivery-record.json>" --receipt "<receipt.json>" --gates "<gates.json>" --min-isolation orchestrator_delegate_readonly
```

Report the evaluator's outcome, blockers and transparency advisory. Delegated read-only review relies on the worker instructions and the coordinator's audits. It provides lower isolation than the default `os_readonly_sandbox`.
