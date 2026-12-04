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

## Definition of Done

- Failing repro recorded before fix (for bugfixes); minimal root-cause diff.
- All matched matrix commands pass against the exact candidate tree (isolated checkout or proven zero-diff working tree).
- Temporary test artifacts cleaned up; touched L1 docs and this matrix updated in the same commit; completed L2 plan deleted.
- Explicit unverified scope reported honestly when higher evidence levels or optional devDependency checks were not run.
