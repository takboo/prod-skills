# prod-skills

> **English** | [简体中文](README.zh-CN.md)

**Production-grade Agent Skills for repositories that already have real users, real data, and real blast radius.**

Most AI coding workflows optimize for zero-to-one demos. `prod-skills` optimizes for **Day 2 through Year 3** — keeping docs truthful to disk, preventing agents from silently wiping production data or faking green checks, and breaking the sycophantic review loop where fixing one reviewer nit spawns three new bugs.

No daemon. No orchestration framework. No database. Just **7 self-contained Markdown skills**, **a single-file Python 3 stdlib read-only review runner**, and **parameterized gate templates** that drop cleanly into any repository.

---

## Install

Install all skills or pick a single self-contained skill via the open [Agent Skills](https://agentskills.io) format:

```sh
# Install the full suite (Claude Code, Codex, Cursor, Antigravity / T3)
npx skills add takboo/prod-skills

# Or install a single self-contained skill (scripts & templates travel with it)
npx skills add takboo/prod-skills --skill prod-gate
npx skills add takboo/prod-skills --skill prod-bootstrap
npx skills add takboo/prod-skills --skill prod-grill
```

You can also symlink or copy `skills/*` into `~/.agents/skills/`, `~/.claude/skills/`, `~/.codex/skills/`, `~/.cursor/skills/`, or pin them inside a repo's `.agents/skills/`.

---

## Core Principles

1. **Policy vs. Mechanism**: Skills define *how* to plan, audit, verify, and review. Your repository's `AGENTS.md` and `docs/workflow.md` define *what* red lines and commands apply. Repo-local rules always win.
2. **Proof over Prose**: Every verification report states exact commands, real exit codes, candidate Git tree OIDs, and an honest evidence level (`Local Behavioral` / `Browser E2E` / `Real Integration` / `Human Acceptance`). Typechecks and mocks never count as real integration proof.
3. **EGM (Elephant-Goldfish Model) Tiered Docs**: Inspired by [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model), authoritative docs (L1) are written for a zero-history "Goldfish" reader — describing *only* what is verified on disk today (zero historical narratives, zero unverified point-in-time counts). Active plans (L2) are deleted in the same commit once settled into L1. Exploratory RFCs (L3) carry an explicit retirement rule.
4. **Code is Memory**: When a bug class or review finding repeats, graduate it from prose warnings into an executable invariant check with paired positive/negative fixtures.
5. **Anti-Loop External Review**: Every `[P0]`/`[P1]` finding is triaged *Repro-Before-Patch*, bounded to **2 automated fix attempts** (`max_fix_rounds = 2`), and evaluated by a deterministic total function across 3 terminal outcomes (`APPROVED` / `APPROVED_WITH_LOGGED_WAIVERS` / `ESCALATED_TO_HUMAN`) — eliminating both sycophantic patching and silent bug dismissal.

---

## The Spine (Idea → Ship, Same-Tree Verified)

```text
[Bootstrap]        [Align & Probe]     [Implement]        [Pre-Approval Settlement]
prod-bootstrap ──▶ prod-grill      ──▶ prod-repro     ──▶ prod-audit
                       │               (TDD slices)           │
              (unknown external                               ▼
                assumptions?)                          prod-settle (L2→L1 + delete L2)
              Gate A: handoff.json                     ※ preserve L2 text/SHA for review
              Gate B: docs/plans/                             │
                                                              ▼ (same candidate tree)
                                                 prod-verify ◀──▶ prod-gate
                                                                      │
                                                                      ▼
                                                        git commit (HEAD^ & HEAD^{tree})
```

**Proportionality (no ceremony for small work)**:
- **Level 0 (single bug / doc fix)**: `prod-repro` → `prod-verify`. No L2 plan.
- **Level 1 (small single-module tweak, ≤ 150 lines)**: align contract + Non-Goals in chat → TDD → `prod-verify` → optional `prod-gate`. No L2 plan.
- **Level 2 (cross-module / schema / external boundary)**: full spine with `prod-grill` (Gate A/B) → `prod-settle` → `prod-verify` + `prod-gate`.

---

## Skill Catalog

| Skill | Role | Self-Contained Assets / Scripts |
| :--- | :--- | :--- |
| **`prod-bootstrap`** | One-time non-destructive setup of `AGENTS.md`, EGM doc hierarchy, verification matrix, and optional gate scripts | `assets/docs/*`, `assets/gates/*`, `assets/runtime/mise.toml.tmpl` |
| **`prod-grill`** | Codebase-grounded interview (`grill-me`) → Gate A probe check (`handoff.json`) → Gate B 5-section ephemeral L2 plan with binding `Non-Goals` | `assets/plan-L2.md.tmpl` |
| **`prod-repro`** | Failing repro before editing, minimal root-cause diff, revert falsified guesses before trying another hypothesis | — |
| **`prod-audit`** | Read-only 5-axis risk audit: callers, lossless persistence, security/isolation guards, rollback & cross-repo boundary, EGM anti-drift | — |
| **`prod-settle`** | Settle L2 contracts into L1 docs, delete L2 plan & index entry, audit L3 RFCs, and graduate recurring bugs into executable invariants **before** final review | — |
| **`prod-verify`** | Run the union of affected `docs/workflow.md` matrix rows against the exact candidate tree and report honest evidence levels | — |
| **`prod-gate`** | Immutable `BASE`+`TARGET_TREE` external read-only review, 4-state Repro-Before-Patch triage, 2-fix circuit breaker, and deterministic 3-outcome derivation | `scripts/ext-review`, `scripts/delivery-policy` |
| **`prod-swarm`** *(optional)* | Thin coordinator adapter mapping `prod-gate` onto Antigravity `/swarm` with zero dev↔reviewer direct loops | — |

---

## Toolchain & Cross-Harness Compatibility

| Component | Runtime Requirement | Notes |
| :--- | :--- | :--- |
| **Core 7 `SKILL.md` protocols** | None (plain Markdown) | Native to Claude Code, Codex CLI, Cursor, Antigravity / T3. Protocols are written in concise English; agents reply in the user's language and match target repo doc language. |
| **`ext-review` & `delivery-policy`** | **Python 3 stdlib only** | Zero Node.js or pip dependencies. Phase 1 ships the verified `codex` backend (`os_readonly_sandbox`, fail-closed `--min-isolation`). |
| **`check-docs.mjs`** *(optional reference gate)* | **Node.js (zero npm deps)** | Parameterized via `egm-docs.config.json`. Non-Node repos may run it via Node or declare their own native doc check in `docs/workflow.md`. |
| **`check-invariants.mjs` / `design-lint.mjs`** *(optional)* | Node.js + repo devDeps (`@babel/parser` / `postcss`) | JS/TS/JSX AST scanner with pluggable `invariants.rules.mjs` and paired positive/negative fixtures. |

Harness setup guides: [Claude Code](docs/adapters/claude-code.md) · [Codex CLI](docs/adapters/codex.md) · [T3 Code](docs/adapters/t3-code.md) · [Antigravity `/swarm`](skills/prod-swarm/SKILL.md).

---

## Running Suite Tests

```sh
# Zero-install tests (Python stdlib CLI/policy + zero-dep Node doc gate)
npm run test:py
npm run test:docs

# Full suite including JS/TS AST invariant tests (requires @babel/parser devDependency)
npm install
npm test
```

---

## Acknowledgments & Inspiration

`prod-skills` stands on the shoulders of three pioneering open-source agent engineering workflows:

- **[`pstack`](https://github.com/cursor/plugins) by Lauren Tan (`@poteto`)** — for pioneering verification-first playbooks, *Prove It Works*, *Subtract Before You Add*, and low-overhead on-demand engineering principles that keep agents honest.
- **[`mattpocock/skills`](https://github.com/mattpocock/skills) by Matt Pocock** — for popularizing small, editable, composable Markdown skills distributed via `npx skills add`, per-repo setup workflows, and the `/grill-me` → spec alignment discipline that stops misalignment before code is written.
- **[`google/elephant-goldfish-model`](https://github.com/google/elephant-goldfish-model) (EGM, [egm.dev](https://egm.dev)) by Dave Rensin / Google** — for pioneering the **Elephant-Goldfish Model** (separating persistent-context drafting from fresh, zero-history Goldfish reviewers) and directory-level `README.md` drift governance that keeps docs faithful to current disk reality.

`prod-skills` builds on these ideas with production-maintenance hardening: EGM-inspired tiered doc governance, executable AST/doc invariant gates, immutable Git tree snapshot reviews, and a circuit-broken external review protocol.
