# Using `prod-skills` with Claude Code

`prod-skills` works natively in Claude Code without any extra plugins or daemons.

## Install

```sh
# Project-local (committed with your repo)
npx skills add takboo/prod-skills

# Or user-global
cp -R skills/* ~/.claude/skills/
```

## Recommended Workflow

1. Run `/repo-bootstrap` once per repository to create `AGENTS.md`, EGM docs, `docs/workflow.md`, and optional gate scripts.
2. For Level 2 work, run `/grill-to-plan` to lock `Non-Goals` and produce an ephemeral `docs/plans/<slug>.md`.
3. Implement vertical TDD slices (use Claude Code subagents or `git worktree` when isolating exploratory work).
4. Run `/blast-radius-audit` → `/egm-settle` → `/verify-by-matrix`.
5. Run `/delivery-gate`: Claude Code stages the settled candidate tree, invokes the bundled `skills/delivery-gate/scripts/ext-review` (using the verified `codex` backend for independent cross-model read-only review), records 4-state triage in `delivery-record.json`, and evaluates the final outcome via `skills/delivery-gate/scripts/delivery-policy`.
