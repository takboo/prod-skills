# Documentation Index (`prod-skills`)

## L1 Authoritative Docs (Current Disk Reality)

| Area | Entry |
| :--- | :--- |
| Repository overview & rules | [README.md](../README.md) · [README.zh-CN.md](../README.zh-CN.md) · [AGENTS.md](../AGENTS.md) |
| Engineering workflow & verification matrix | [docs/workflow.md](workflow.md) |
| Harness adapter guides | [Claude Code](adapters/claude-code.md) · [Codex CLI](adapters/codex.md) · [T3 Code](adapters/t3-code.md) |
| Core 7 skills | [repo-bootstrap](../skills/repo-bootstrap/SKILL.md) · [grill-to-plan](../skills/grill-to-plan/SKILL.md) · [repro-first-bugfix](../skills/repro-first-bugfix/SKILL.md) · [blast-radius-audit](../skills/blast-radius-audit/SKILL.md) · [egm-settle](../skills/egm-settle/SKILL.md) · [verify-by-matrix](../skills/verify-by-matrix/SKILL.md) · [delivery-gate](../skills/delivery-gate/SKILL.md) |
| Optional harness skill | [antigravity-swarm](../skills/antigravity-swarm/SKILL.md) |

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
