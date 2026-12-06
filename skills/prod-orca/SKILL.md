---
name: prod-orca
description: Coordinate visible local Orca workers and deliver independent prod-gate evidence.
disable-model-invocation: true
---

# Local Orca delivery

Use this adapter only on explicit `prod-orca` invocation. Read the repository instructions and the installed `prod-ship` and `prod-gate` skills. They own delivery phases, review policy and commit authorization.

## Use the local Orca guides

1. Resolve `ORCA` once. Use `ORCA_CLI_COMMAND` when set, otherwise `orca-dev` when `ORCA_DEV_REPO_ROOT` is set, `orca-ide` on Linux outside an Orca-managed terminal, or `orca` elsewhere. Run `ORCA skills get orca-cli` and `ORCA skills get orchestration`. If the selected executable cannot supply both guides, report its error and stop before dispatch. Retain that executable for the run.
2. Use the guides for supervised worker dispatch, return mail and recovery. Verify the workspace is the intended repository on the local Orca host. Outside Orca, use only the coordinator's own verified terminal identity if the running CLI permits it, and recover full results from the scoped Run inbox without consuming its mail.
3. Give the implementation worker the brief required by `prod-ship`. The coordinator owns the Run and mediates all communication between roles. After implementation settles, complete the applicable `prod-ship` phases and pin `BASE` and `TARGET_TREE` for same-tree verification and review.

## Deliver the review to prod-gate

Use Orca review when the delegated isolation level is permitted. When OS read-only isolation is required, use the default `prod-gate` channel.

1. After all writers settle, record HEAD, the index tree and a checkout content manifest of paths, modes, file bytes and symlink targets. Include dirty, untracked and ignored files, or use a clean isolated checkout.
2. Use the [receipt and gate inputs](references/receipt.md) to write the review brief. Require review against both pinned Git objects and `worker_done` carrying the full verdict and inspection evidence in its body or a report path plus its SHA-256. Save and hash the exact brief outside the checkout. Dispatch a fresh, read-only worker from a different provider than the implementing agent. Restrict review writes to the external report artifact.
3. Match the full successful `worker_done` to its Run, Task, Dispatch, workspace and assignee. Compare the stored Task spec's UTF-8 bytes to the original brief and establish the actual reviewer provider and model from dispatch-bound evidence. Keep the original verdict bytes. A completed Task can return `Changes Requested`. Repeat the checkout snapshot and set `working_tree_unchanged` only if it matches.
4. Evaluate using the receipt reference. Missing or ambiguous evidence is a `REVIEWER_GAP`. Follow `prod-gate` for triage and changed-tree review, and report the actual outcome and isolation advisory.
