---
name: prod-bootstrap
description: >-
  Non-destructively initialize brand-new repositories or upgrade existing
  repositories with AGENTS.md (preserving custom project red lines while
  adding idempotent default prod-ship workflow routing), EGM documentation
  tiers (L1/L2/Backlog/L3), a change-surface verification matrix, and optional
  executable doc/invariant/design gate templates from this skill's assets.
---

# Repo Bootstrap

Initialize a **brand-new repository** or upgrade an **existing repository** with production governance scaffolding without overwriting custom project red lines, business docs, or adding unapproved dependencies.

## Inputs to Inspect First (Read-Only)

1. Root `README.md` and existing `AGENTS.md` / `CLAUDE.md` (if any).
2. Toolchain manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `mise.toml`).
3. Existing `docs/` layout, top-level source directories (e.g., `src/`, `packages/`, `cmd/`), and CI workflows.

## Steps

1. **Detect stack and confirm options** with the user:
   - Primary documentation language of the target repo (match existing docs, or ask for a brand-new repo).
   - Documentation gate: Node.js reference `check-docs.mjs` (zero npm deps) OR a project-native doc-check command registered in `docs/workflow.md`.
   - Optional gates: JS/TS AST `check-invariants.mjs` (requires `@babel/parser`), frontend `design-lint.mjs` (requires `@babel/parser` + `postcss`), and `mise.toml`.
2. **Initialize or upgrade `AGENTS.md` (brand-new and existing repos)**:
   - **Brand-new repo** (missing or empty `AGENTS.md`): instantiate `assets/docs/AGENTS.md.tmpl` (including the sentinel-wrapped natural-language `prod-ship` default workflow routing section) and replace `<placeholders>` with verified project invariants.
   - **Existing repo** (non-empty custom `AGENTS.md`): preserve all existing project red lines verbatim, respect any explicit opt-out, append the canonical `<!-- prod-skills:default-workflow:start -->` ... `<!-- prod-skills:default-workflow:end -->` section from `assets/docs/AGENTS.md.tmpl` once if missing, and no-op if the sentinel block or an equivalent default `prod-ship` routing rule is already present (never duplicate on repeat runs).
3. **Instantiate remaining templates from this skill's `assets/` directory** (resolve relative to this `SKILL.md`'s parent folder):
   - `assets/docs/`: `docs-README.md.tmpl`, `docs-workflow.md.tmpl`, `docs-backlog.md.tmpl`, and optional `rfc-L3.md.tmpl`.
   - `assets/gates/`: `check-docs.mjs` + `egm-docs.config.json.tmpl` (when Node doc gate is selected); optional `check-invariants.mjs`, `invariants.rules.mjs.tmpl`, `invariants-lint.test.ts.tmpl`, and `design-lint.mjs.tmpl`.
   - `assets/runtime/`: optional `mise.toml.tmpl`.
   - Create concise placeholder `README.md` files for configured top-level source subdirectories if missing.
4. **Merge safely**:
   - **NEVER** overwrite non-empty `AGENTS.md`, `docs/README.md`, or `docs/workflow.md`; apply targeted additive diffs preserving existing project red lines and commands.
   - **NEVER** fabricate test commands or verification matrix rows that do not exist yet; record only verified commands and mark pending rows explicitly.
   - **NEVER** install third-party packages without explicit user approval, and **NEVER** force `.mjs` gates onto a non-Node repository.
5. **Verify**: Run the enabled documentation check command immediately and confirm exit code `0`.

Language: Reply in the user's language; match the target repository's existing documentation language.
