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

## Optional Orca integration evidence

The [Orca adapter](../skills/prod-orca/SKILL.md) uses the existing documentation and skills rows. To claim **Real Integration**, identify the local Orca build, workspace and candidate tree. Exercise a supervised dispatch through its terminal Task outcome, recover its full scoped result and evaluate the attributable cross-provider receipt with the same-tree gates. For a clean, passing candidate, verify approval with the explicit delegate isolation level and the lower-isolation advisory. Re-evaluate under the default OS minimum and with stale or incomplete receipt evidence and verify escalation. A test of recovery from outside Orca covers that path only when the external coordinator actually retrieves the matching result.

Record the exercised host, channel, commands, results and gaps outside the checkout. CI provides local behavioral coverage and has no Orca runtime dependency.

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
