---
name: prod-orca
description: >-
  Opt-in scheduling adapter for verified local Orca sessions. Activate only on
  explicit prod-orca / Orca worker request or when opted in via host/repo
  instructions AND verified Orca session binding; never auto-activate merely
  because installed.
---

# Local Orca Delivery Adapter

Opt-in scheduling adapter for verified local Orca-hosted sessions. Read repository instructions and the installed `prod-ship` and `prod-gate` skills; they own delivery phases, review policy, circuit breakers, and commit authorization. Installing `prod-orca` makes it available only — never auto-activate merely because installed.

## 1. Activation, Host Ownership & Dispatch Availability

Activate `prod-orca` **ONLY** when:
- **Priority 2**: the user explicitly invokes `prod-orca` or explicitly requests Orca workers, **OR**
- **Priority 3**: the user explicitly opted into `prod-orca` via host or repository instructions **AND** both checks below succeed for the current session.

Keep **host ownership**, **dispatch availability**, and **review channel** strictly independent:

1. **Host Ownership (explicit Orca session surfaces)**:
   - **Verified auto-routing surface — Orca-managed structured chat sessions**: require `ORCA_STRUCTURED_SESSION=1` + `ORCA_AGENT_SESSION_ID`, NO inner owning host (such as T3 Code), **AND** `ORCA status --json` returning `result.caller.live == true` with `result.caller.orcaSessionId == "orca_session_id:" + ORCA_AGENT_SESSION_ID`.
   - **Orca-managed terminals** (e.g., `ORCA_TERMINAL_HANDLE` inside Orca): a separate Orca-hosted surface that is **not yet independently verified** for auto-routing; treat it conservatively rather than claiming verified parity, do not conflate it with external non-Orca sessions, and note that running another inner host inside an Orca terminal does not establish Orca ownership over that inner host.
   - **External sessions outside Orca** (`caller: null` / non-Orca host): explicitly unsupported — legacy external-session compatibility is removed. Merely having Orca installed on the machine does **not** establish Orca ownership.
2. **Dispatch Availability**:
   - Resolve `ORCA` once: use `ORCA_CLI_COMMAND` when set, else `orca-dev` when `ORCA_DEV_REPO_ROOT` is set, `orca-ide` on Linux when not inside an Orca-managed terminal, else `orca`. Retain that executable for the run.
   - Check all three dispatch-availability prerequisites (failure of any one is a **dispatch-availability failure**):
     1. **Guides**: load `ORCA skills get orca-cli` and `ORCA skills get orchestration`.
     2. **IPC reachability**: verify `ORCA` IPC is reachable (on sandbox `runtime_access_denied`, escalate per the `orca-cli` guide; if escalation is unavailable or prohibited by policy, treat it as a dispatch-availability failure).
     3. **Worktree binding**: verify `ORCA worktree current --json` succeeds and matches the target repository path.
   - On any host-ownership failure or dispatch-availability failure, apply one consistent rule:
     - **Priority 2 (explicit `prod-orca` request)**: report the exact failure reason and stop without silent fallback (never substitute built-in subagents).
     - **Priority 3 (opt-in auto-routing)**: report the dispatch gap honestly and fall back cleanly to generic `prod-ship` without claiming Orca dispatch or cross-routing.

## 2. Orca Worker Coordination

Once `prod-orca` is active, a single coordinator owns the Run and mediates all communication between roles:

1. Coordinate exclusively via Orca workers per the loaded `orca-cli` and `orchestration` guides — do **not** substitute built-in subagents, duplicate dispatches, or cross-route into another host's orchestrator.
2. Brief every implementation worker per `prod-ship` (starting commit OID, owned files, invariants, `Non-Goals`, targeted verification commands).
3. After implementation settles, complete the applicable `prod-ship` phases (`prod-audit` → `prod-settle` → `prod-verify` → `prod-gate`) and pin immutable `BASE` (`git rev-parse --verify 'HEAD^{commit}'`) and `TARGET_TREE` (`git write-tree`) for same-tree verification and review.

## 3. Review Channel (Independent)

1. **Default OS read-only sandbox (`ext-review`)**:
   - `prod-gate/scripts/ext-review` (`os_readonly_sandbox`) remains the default review channel and composes directly with `prod-orca` implementation dispatch.
2. **Optional Orca delegated cross-provider review (`orchestrator_delegate_readonly`)**:
   - Use only when delegated isolation is explicitly permitted by user/policy.
   - After all writers settle, record `HEAD`, the index tree (`TARGET_TREE`), and a pre-review checkout content manifest of paths, modes, file bytes, and symlink targets (including dirty, untracked, and ignored files, or use a clean isolated checkout).
   - Write the review brief outside the checkout using [references/receipt.md](references/receipt.md), requiring review against both pinned Git objects (`BASE`, `TARGET_TREE`) and `worker_done` carrying the full verdict and inspection evidence in its body or a report path plus its SHA-256. Hash the exact UTF-8 brief (`expected_request_sha256`).
   - Dispatch a fresh, read-only Orca worker from a different provider than the implementing agent, **passing the exact review brief file directly via `--spec-file <brief.md>` so the stored Orca Task spec's UTF-8 bytes match `expected_request_sha256` and `receipt.request_sha256` byte-for-byte** (never wrap or reference a separate brief file whose SHA-256 differs from the stored Task spec). Restrict review writes strictly to the external report artifact.
   - Match the completed `worker_done` to its Run, Task, Dispatch, workspace, and assignee. Verify the stored Task spec's exact UTF-8 bytes SHA-256 equals `expected_request_sha256` and `receipt.request_sha256`, establish actual `reviewer_provider` and `reviewer_model` from dispatch-bound evidence, and preserve the original verdict bytes (`output_file` + `output_sha256`). A completed Task can return `Changes Requested`. Repeat the checkout snapshot and set `working_tree_unchanged: true` only if it matches.
   - Evaluate using [references/receipt.md](references/receipt.md) with `delivery-policy evaluate --min-isolation orchestrator_delegate_readonly`. Missing or ambiguous evidence is a `REVIEWER_GAP`. Follow `prod-gate` for triage and changed-tree review, and report the actual outcome and isolation advisory honestly.

Language: Reply in the user's language; match the target repository's existing documentation language.
