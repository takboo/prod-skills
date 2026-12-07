# Documentation Index (`prod-skills`)

## L1 Authoritative Docs (Current Disk Reality)

| Area | Entry |
| :--- | :--- |
| Repository overview & rules | [README.md](../README.md) · [README.zh-CN.md](../README.zh-CN.md) · [AGENTS.md](../AGENTS.md) |
| Engineering workflow & verification matrix | [docs/workflow.md](workflow.md) |
| Harness adapter guides | [Claude Code](adapters/claude-code.md) · [Codex CLI](adapters/codex.md) · [T3 Code](adapters/t3-code.md) |
| Core 8 skills | [prod-bootstrap](../skills/prod-bootstrap/SKILL.md) · [prod-grill](../skills/prod-grill/SKILL.md) · [prod-repro](../skills/prod-repro/SKILL.md) · [prod-audit](../skills/prod-audit/SKILL.md) · [prod-settle](../skills/prod-settle/SKILL.md) · [prod-verify](../skills/prod-verify/SKILL.md) · [prod-gate](../skills/prod-gate/SKILL.md) · [prod-ship](../skills/prod-ship/SKILL.md) |
| Optional harness skills | [prod-t3](../skills/prod-t3/SKILL.md) (opt-in T3 Code sessions) · [prod-orca](../skills/prod-orca/SKILL.md) (opt-in verified local Orca structured chat sessions) · [prod-swarm](../skills/prod-swarm/SKILL.md) (opt-in standalone Antigravity Swarm) |

## L2 Active Plans (On-Demand, Deleted on Settlement)

- No active L2 plan. See [docs/backlog.md](backlog.md) for uncommitted candidates.

## Uncommitted Backlog

- [docs/backlog.md](backlog.md) — Uncommitted ideas, open decisions, and probe dependencies (not L1 fact, not committed L2 plans).

## L3 Exploratory RFCs (`EXPLORATORY / UNVERIFIED`)

| RFC | Wake-Up / Retirement Condition |
| :--- | :--- |
| *(none)* | — |

> **EGM Tiering Rules**:
> 1. **L1 Authoritative** (`README.md`, `AGENTS.md`, `docs/*.md`, `docs/adapters/*.md`, `skills/*/SKILL.md`): verified disk reality only.
> 2. **L2 Active Plans** (`docs/plans/<slug>.md`): opened only for a committed Level 2 goal; settle durable contracts into L1 and delete the L2 file + index entry in the same commit.
> 3. **Backlog** (`docs/backlog.md`): uncommitted candidates only.
> 4. **L3 Exploratory RFCs** (`docs/design/rfc-*.md`): never treated as implementation specs; must carry `EXPLORATORY / UNVERIFIED` and a retirement rule, and must be deleted once adopted, rejected, or expired.
