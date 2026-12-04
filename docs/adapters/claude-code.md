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

1. Run `/prod-bootstrap` once per repository to create `AGENTS.md`, EGM docs, `docs/workflow.md`, and optional gate scripts.
2. For Level 2 work, run `/prod-grill` to lock `Non-Goals` and produce an ephemeral `docs/plans/<slug>.md`.
3. Implement vertical TDD slices (use Claude Code subagents or `git worktree` when isolating exploratory work).
4. Run `/prod-audit` → `/prod-settle` → `/prod-verify`.
5. Run `/prod-gate`: Claude Code stages the settled candidate tree, invokes the bundled `skills/prod-gate/scripts/ext-review` (using the verified `codex` backend for independent cross-model read-only review), records 4-state triage in `delivery-record.json`, and evaluates the final outcome via `skills/prod-gate/scripts/delivery-policy`.
