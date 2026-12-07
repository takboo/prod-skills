# Verification Workflow & Evidence Matrix

## Evidence Levels

| Level | What It Proves | What It Cannot Prove |
| :--- | :--- | :--- |
| **Local Behavioral** | Implementation behavior under specified inputs and failure modes | Real external services, browser rendering, or production infra |
| **Browser E2E** | Real frontend-to-backend flows in a browser | Real external infra or non-mocked downstream devices |
| **Real Integration** | Actual behavior on the named target environment / dependency | Other environments, scales, or untested failure modes |
| **Human Acceptance** | Recorded user task walkthrough | Unrecorded scope or unverified edge cases |

## Change-Surface Verification Matrix

Take the union of all rows matching touched files and callers.

| Change Surface | Mandatory Commands | Key Failure Assertions | Evidence Level |
| :--- | :--- | :--- | :--- |
| Documentation & doc gate (`README*.md`, `AGENTS.md`, `docs/`, `egm-docs.config.json`, `skills/prod-bootstrap/assets/gates/check-docs.mjs`, `skills/prod-bootstrap/assets/gates/egm-docs.config.json.tmpl`) | `npm run test:docs` and `node skills/prod-bootstrap/assets/gates/check-docs.mjs .` | Zero dead local links, valid `#anchor` headings, zero orphan RFCs, `.agents` skipped by default | Local Behavioral |
| Skills, templates, `ext-review` & `delivery-policy` (`skills/`, `tests/test_*.py`) | `npm run test:py` | Self-contained single-skill install, additive idempotent `AGENTS.md` upgrade, harness-agnostic core skills, fail-closed `ext-review` isolation, deterministic `delivery-policy` outcomes | Local Behavioral |
| Optional JS/TS AST invariant gate (`skills/prod-bootstrap/assets/gates/check-invariants.mjs`, `tests/test_check_invariants.mjs`) | `npm run test:js` *(conditional: requires devDependency `@babel/parser` via `npm install`)* | AST invariant rules pass paired positive/negative fixtures | Local Behavioral |
| CI workflow (`.github/workflows/ci.yml`) | `npm run test:py`, `npm run test:docs`, `node skills/prod-bootstrap/assets/gates/check-docs.mjs .` *(plus `npm run test:js` when `@babel/parser` is installed)* | Mirrored zero-install checks and optional AST invariant tests pass locally; executable bits preserved on `skills/prod-gate/scripts/*` | Local Behavioral *(GitHub Actions execution: `Real Integration`)* |

## Optional harness adapter integration evidence

The optional harness adapters ([prod-t3](../skills/prod-t3/SKILL.md), [prod-orca](../skills/prod-orca/SKILL.md), and [prod-swarm](../skills/prod-swarm/SKILL.md)) use the existing documentation and skills rows for `Local Behavioral` checks. Surface verification boundaries:
- **`prod-t3`**: `T3 + Codex` is the primary supported surface with `t3_thread_configure({})` thread binding, `orchestrator_capabilities`, and `delegate_task(role: "review")` cross-provider review receipt verified (full new-session opt-in skill discovery and routing is verified per host install); `T3 + Antigravity` has observed shell-variable and MCP tool-exposure inconsistencies and remains unverified until explicitly tested.
- **`prod-orca`**: Orca-managed structured chat (`ORCA_STRUCTURED_SESSION=1` + `ORCA_AGENT_SESSION_ID` verified via `ORCA status --json`) is the verified auto-routing surface; Orca-managed terminals (`ORCA_TERMINAL_HANDLE`) are a separate Orca-hosted surface not yet independently verified for auto-routing; external sessions outside Orca (`caller: null`) are unsupported.

To claim **Real Integration** for an adapter, identify the exact local host build, provider/surface, workspace, and candidate tree, and verify:

1. **Unenabled negative case**: With the adapter installed but neither opted into via host/repo instructions nor explicitly requested, ordinary delivery falls back cleanly to generic `prod-ship` without activating the adapter.
2. **Enabled positive case (fresh-session discovery & routing)**: In a fresh session with the installed adapter opted into via host or repository instructions, verify that an ordinary delivery prompt discovers the installed adapter and routes through it without explicit invocation.
3. **Nested host counterexample**: Verify host-ownership boundaries hold under nesting (e.g., Antigravity provider inside T3 Code remains T3-owned rather than routing to `prod-swarm`; another inner host inside an Orca terminal is not claimed by `prod-orca`; external sessions outside Orca with `caller: null` are rejected by `prod-orca`; `prod-swarm` refuses Orca-owned and T3-owned sessions).
4. **Default `ext-review` composition**: Verify adapter-dispatched implementation composes cleanly with `prod-gate/scripts/ext-review` (`os_readonly_sandbox`) and same-tree gates.
5. **Optional delegated review (`orchestrator_delegate_readonly`, `prod-t3` / `prod-orca`)**: Exercise a cross-provider delegated review through terminal completion and evaluate the attributable receipt against same-tree gates with `--min-isolation orchestrator_delegate_readonly` (verifying approval and the lower-isolation transparency advisory), then re-evaluate under the default `os_readonly_sandbox` minimum and with stale or incomplete receipt evidence to verify deterministic escalation. For `prod-orca` delegated review specifically, pass the exact review brief file via `--spec-file <brief.md>` and verify the stored Orca Task spec's exact UTF-8 bytes SHA-256 strictly matches both `expected_request_sha256` and `receipt.request_sha256`.
6. **Standalone Swarm execution (`prod-swarm`)**: Verify real native `swarm` tool lifecycle execution (`title`, `add`, and cleanup `kill`) inside standalone Antigravity App or standalone `agy` CLI with final independent `prod-gate` review separation.

Record the exercised host, channel, commands, results, and gaps outside the checkout. CI provides `Local Behavioral` coverage only and has no external host runtime dependency.

## CI Mirror

GitHub Actions ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) mirrors this matrix on `push` and `pull_request` targeting `main`, plus manual `workflow_dispatch`, with top-level `contents: read` permissions and PR-only concurrency cancellation (per-ref groups on `pull_request`, per-run `github.run_id` groups on non-PR pushes and manual dispatches so queued `main` runs are never cancelled):

- **`zero-install`**: Runs on `ubuntu-latest` (Python `3.10` + Node `22`, Python `3.12` + Node `26`) and `macos-latest` (Python `3.12` + Node `26`) with `node_modules` verified absent (`test ! -d node_modules`) and executable script bits checked, then executes `npm run test:py`, `npm run test:docs`, and `node skills/prod-bootstrap/assets/gates/check-docs.mjs .`.
- **`ast-invariants`**: Runs on `ubuntu-latest` (Node `26`), installs the optional `@babel/parser` devDependency via `npm install --ignore-scripts --no-audit --no-fund`, and executes `npm run test:js`.

Local matrix runs provide `Local Behavioral` evidence only; live GitHub Actions execution provides `Real Integration` evidence only once run on GitHub. Automated CD, package publishing, and release tagging are intentionally omitted because `package.json` is `"private": true` and distribution is Git-native via `npx skills add takboo/prod-skills`.

## Definition of Done

- Failing repro recorded before fix (for bugfixes); minimal root-cause diff.
- All matched matrix commands pass against the exact candidate tree (isolated checkout or proven zero-diff working tree).
- Temporary test artifacts cleaned up; touched L1 docs and this matrix updated in the same commit; completed L2 plan deleted.
- Explicit unverified scope reported honestly when higher evidence levels or optional devDependency checks were not run.
