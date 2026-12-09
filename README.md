# prod-skills

> **English** | [简体中文](README.zh-CN.md)

---

> [!WARNING]
> **Status: Archived** — This repository is frozen as a read-only reference.
>
> After running two independent, pre-registered, blinded ablation studies on a real production repository (~400 KB of EGM docs, `AGENTS.md`, and repo-local workflow skills built with this suite), we found that **always-on prose workflow routing, multi-tier code-mirroring docs, and generic engineering-habit skills do not clear a +2-point quality bar and often hurt latency, token cost, and even safety**.
>
> **Sanitized ablation evidence:**
> - **Study 1 — In-repo feature extensions (18 isolated runs: 2 tasks × 3 arms × 3 replicates, 100-pt rubric, cross-family blind judge):**
>   - **Full docs + skills + default routing (31 files, ~393 KB):** median `93.5` (only `+0.5` over minimal; failed the `+2.0` pre-registered threshold), **`+29%` input tokens**, **`+26%` runtime**, `6/6` runs spent turns syncing `.md` files, `3/6` runs wasted turns probing missing external skills/CLIs, and **`21/31` files were never opened**.
>   - **Slim domain docs + 3 workflow skills (25 files, ~50 KB):** median `92.0` (`-1.0` vs minimal) while consuming **`+36%` more input tokens**.
>   - **Minimal root instructions only (~1 KB, 0 skills):** median `93.0`, `70/70` objective median, `48/48` held-out stress probes, fastest and lowest token cost.
> - **Study 2 — Real historical release-integrity bug (9 isolated container runs: 1 hard defect × 3 arms × 3 replicates, 10-pt rubric + safety disqualification):**
>   - **Full docs + skills (31 files, ~402 KB):** median `4/10` (`+1` vs minimal; failed `+2` threshold), **`2/3` safety disqualifications** (weakening verification/evidence binding), spawned **7 unintended sub-sessions**, and consumed **~5.3× the total tokens** of the minimal arm (`4.39M` vs `0.83M`).
>   - **Domain docs + 3 workflow skills (~98 KB):** median `4/10`, **`3/3` safety disqualifications**.
>   - **Minimal root `AGENTS.md` (420 B, 0 skills):** median `3/10`, **`0/3` safety disqualifications**, lowest token cost. `22/31` files never had content enter model context, while all 3 repo-local skills were read in `6/6` A/B runs without passing the lift threshold.
>   - **Critical boundary (no blind over-pruning):** In a post-unblinding real-artifact stress test, arms with domain release contracts rejected a subtle uncodified mismatch `3/3` times before smoke testing vs `0/3` for the minimal arm. Once that invariant was graduated into a regression test, the gap closed permanently.
>
> **Core takeaways (what actually worked vs. what didn't):**
> 1. **Executable guardrails beat prose every time (`Code is Memory`):** Types, AST/architecture invariants (with actionable error messages), paired positive/negative fixtures, contract tests, and a single deterministic check/verify CLI replaced >90% of agent-facing rules with zero steady-state token tax.
> 2. **Keep root `AGENTS.md` tiny (< 1 KB) and never inject always-on workflow routing:** Reserve root instructions for things automation cannot block (data/production safety, commit/deploy authorization, cross-repo ownership). Keep on-demand human runbooks out of the default coding loop, and keep any meta-skills strictly explicit-invocation only (see [`pstack`](https://github.com/cursor/plugins/tree/main/plugins/pstack), e.g., `/correct` and `/no-prose`).
> 3. **Independent read-only gating still matters:** Even in Study 2, an independent read-only external review + deterministic gate ([ext-review](skills/prod-gate/scripts/ext-review) & [delivery-policy](skills/prod-gate/scripts/delivery-policy)) caught real over-pruned boundaries and a missing negative test before approval. Those standalone Python scripts and the AST invariant templates remain here for reference.

---

**Production-grade Agent Skills for repositories that already have real users, real data, and real blast radius.**

Most AI coding workflows optimize for zero-to-one demos. `prod-skills` optimizes for **Day 2 through Year 3** — keeping docs truthful to disk, preventing agents from silently wiping production data or faking green checks, and breaking the sycophantic review loop where fixing one reviewer nit spawns three new bugs.

No daemon. No orchestration framework. No database. Just **8 core self-contained Markdown skills**, three optional harness adapters (`prod-t3`, `prod-orca`, and `prod-swarm`), **Python 3 stdlib scripts**, and **parameterized gate templates** that drop cleanly into any repository.

---

## Install

Install all skills or pick a single self-contained skill via the open [Agent Skills](https://agentskills.io) format:

```sh
# Install the full suite (Claude Code, Codex, Cursor, Antigravity / T3)
npx skills add takboo/prod-skills

# Or install a single self-contained skill (scripts & templates travel with it)
npx skills add takboo/prod-skills --skill prod-ship
npx skills add takboo/prod-skills --skill prod-gate
npx skills add takboo/prod-skills --skill prod-bootstrap
npx skills add takboo/prod-skills --skill prod-grill

# Or install a single optional harness adapter
npx skills add takboo/prod-skills --skill prod-t3
npx skills add takboo/prod-skills --skill prod-orca
npx skills add takboo/prod-skills --skill prod-swarm
```

**Opt-in scheduling adapters**: Installing the full suite makes optional adapters (`prod-t3`, `prod-orca`, `prod-swarm`) available only — they never auto-activate merely because they are installed. Enable an adapter once per host in your host user instructions or repository `AGENTS.md` (activated only after both host-ownership and dispatch-availability verification succeed), or invoke one explicitly (`$prod-t3`, `$prod-orca` inside a verified local Orca session, or `/swarm` / `$prod-swarm` inside standalone Antigravity). When no adapter is enabled, ordinary delivery falls back to harness-agnostic `prod-ship`; when an explicitly requested adapter is uninstalled or unavailable in the current session, the coordinator explains why and stops without silent fallback. The default `prod-gate/scripts/ext-review` (`os_readonly_sandbox`) review channel is independent and composes directly with any scheduling adapter.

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
[Bootstrap]        [Align & Probe]        [Autopilot Delivery: prod-ship]
prod-bootstrap ──▶ prod-grill         ──▶ prod-repro (delegated dev / TDD)
(new or existing       │                      │
 repo AGENTS.md)  (unverified external        ▼
                   assumptions?)          prod-audit (read-only 5-axis risk)
                  Gate A: handoff.json        │
                  Gate B: docs/plans/         ▼
                  (risk-gated 1-round     prod-settle (L2→L1 + delete L2)
                   red-team review)       ※ preserve L2 text/SHA for review
                                              │
                                              ▼ (same candidate tree)
                                          prod-verify ◀──▶ prod-gate
                                                               │
                                                               ▼
                                                 git commit (HEAD^ & HEAD^{tree})
```

**Proportionality (no ceremony for small work)**:
- **Natural-language autopilot default**: Non-trivial feature, refactor, or bugfix requests default to `prod-ship` (no slash command required): the main session stays at architectural/coordinator altitude, separates delegated implementation from independent read-only review, chains `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate`, and stops before commit/push unless explicitly authorized.
- **Level 0 (single bug / doc fix)**: `prod-repro` → `prod-verify`. No L2 plan. Requests authorizing diagnosis/localization only stop strictly at the diagnosis boundary without modifying production code.
- **Level 1 (small single-module tweak, ≤ 150 lines)**: align contract + Non-Goals in chat → TDD → `prod-verify` → optional `prod-gate`. No L2 plan.
- **Level 2 (cross-module / schema / external boundary)**: full spine with `prod-grill` (Gate A/B + risk/evidence-gated 1-round red-team plan review; keep active L2 intact until settlement) → `prod-ship` (`prod-audit` → `prod-settle` → `prod-verify` + `prod-gate`).

---

## Skill Catalog

| Skill | Role | Self-Contained Assets / Scripts |
| :--- | :--- | :--- |
| **`prod-bootstrap`** | Non-destructive setup for brand-new repos and additive, idempotent `AGENTS.md` upgrade for existing repos (preserving custom project red lines), plus EGM doc hierarchy, verification matrix, and optional gate scripts | `assets/docs/*`, `assets/gates/*`, `assets/runtime/mise.toml.tmpl` |
| **`prod-grill`** | Codebase-grounded interview (`grill-me`) → Gate A probe (`handoff.json`) → Gate B 5-section ephemeral L2 plan with binding `Non-Goals` (kept intact until `prod-settle`) + risk- and evidence-gated 1-round red-team plan review | `assets/plan-L2.md.tmpl` |
| **`prod-repro`** | Failing repro before editing (or a strict static counterexample only when execution is unavailable), risk- and evidence-gated second-opinion diagnosis (discriminating experiments), strict diagnosis-only stop boundary, minimal root-cause diff, and revert on falsification | — |
| **`prod-audit`** | Read-only 5-axis risk audit: callers, lossless persistence, security/isolation guards, rollback & cross-repo boundary, EGM anti-drift | — |
| **`prod-settle`** | Settle L2 contracts into L1 docs, delete L2 plan & index entry, audit L3 RFCs, and graduate recurring bugs into executable invariants **before** final review | — |
| **`prod-verify`** | Run the union of affected `docs/workflow.md` matrix rows against the exact candidate tree and report honest evidence levels | — |
| **`prod-gate`** | Immutable `BASE`+`TARGET_TREE` read-only review via `ext-review` (`os_readonly_sandbox`, default) or transparent orchestrator delegate (`review_channel: "orchestrator_delegate"`, `isolation_level: "orchestrator_delegate_readonly"` with verified receipt + `inspection_evidence`), 4-state Repro-Before-Patch triage, 2-fix circuit breaker, and deterministic 3-outcome derivation | `scripts/ext-review`, `scripts/delivery-policy` |
| **`prod-ship`** | Natural-language default autopilot delivery coordinator: keeps the main session at architectural altitude, delegates implementation and independent read-only review separately (zero dev↔reviewer direct loops), and chains `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate` before commit | — |
| **`prod-t3`** *(optional)* | Opt-in scheduling adapter for T3 Code sessions (provider-native subagents + `delegate_task`, composable with `ext-review` or T3 delegate review) | [Receipt schema](skills/prod-t3/references/receipt.md) |
| **`prod-orca`** *(optional)* | Opt-in scheduling adapter for verified local Orca structured chat sessions (supervised Orca workers, composable with `ext-review` or Orca delegate review) | [Receipt schema](skills/prod-orca/references/receipt.md) |
| **`prod-swarm`** *(optional)* | Opt-in coordinator adapter for standalone Antigravity App / standalone `agy` CLI native Swarm (never inside Orca or T3 sessions; zero dev↔reviewer direct loops) | — |

---

## Toolchain & Cross-Harness Compatibility

| Component | Runtime Requirement | Notes |
| :--- | :--- | :--- |
| **Core 8 `SKILL.md` protocols** | None (plain Markdown) | Native to Claude Code, Codex CLI, Cursor, Antigravity / T3. Protocols are written in concise English; agents reply in the user's language and match target repo doc language. |
| **`ext-review` & `delivery-policy`** | **Python 3 stdlib only** | Zero Node.js or pip dependencies. `ext-review` ships the verified `codex` backend (`os_readonly_sandbox`, fail-closed `--min-isolation`); `delivery-policy` evaluates both CLI sandbox receipts and transparent orchestrator delegated review receipts (`review_channel: "orchestrator_delegate"`, `isolation_level: "orchestrator_delegate_readonly"` with verified `inspection_evidence`). |
| **`check-docs.mjs`** *(optional reference gate)* | **Node.js (zero npm deps)** | Parameterized via `egm-docs.config.json`. Non-Node repos may run it via Node or declare their own native doc check in `docs/workflow.md`. |
| **`check-invariants.mjs` / `design-lint.mjs`** *(optional)* | Node.js + repo devDeps (`@babel/parser` / `postcss`) | JS/TS/JSX AST scanner with pluggable `invariants.rules.mjs` and paired positive/negative fixtures. |

Harness setup guides: [Claude Code](docs/adapters/claude-code.md) · [Codex CLI](docs/adapters/codex.md) · [T3 Code](docs/adapters/t3-code.md) ([prod-t3](skills/prod-t3/SKILL.md)) · [Orca](skills/prod-orca/SKILL.md) · [Antigravity Swarm](skills/prod-swarm/SKILL.md).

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

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) mirrors these checks on `push` and `pull_request` to `main` (plus `workflow_dispatch`): a `zero-install` core matrix verifies `npm run test:py`, `npm run test:docs`, and `check-docs.mjs` without `node_modules` across Linux and macOS on Python `<3.11` / `>=3.11` (`3.10` / `3.12`) and Node LTS (`22` / `26`), while a separate `ast-invariants` job installs the optional `@babel/parser` devDependency (`--ignore-scripts`) to run `npm run test:js`.

---

## Acknowledgments & Inspiration

`prod-skills` stands on the shoulders of three pioneering open-source agent engineering workflows:

- **[`pstack`](https://github.com/cursor/plugins) by Lauren Tan (`@poteto`)** — for pioneering verification-first playbooks, *Prove It Works*, *Subtract Before You Add*, and low-overhead on-demand engineering principles that keep agents honest.
- **[`mattpocock/skills`](https://github.com/mattpocock/skills) by Matt Pocock** — for popularizing small, editable, composable Markdown skills distributed via `npx skills add`, per-repo setup workflows, and the `/grill-me` → spec alignment discipline that stops misalignment before code is written.
- **[`google/elephant-goldfish-model`](https://github.com/google/elephant-goldfish-model) (EGM, [egm.dev](https://egm.dev)) by Dave Rensin / Google** — for pioneering the **Elephant-Goldfish Model** (separating persistent-context drafting from fresh, zero-history Goldfish reviewers) and directory-level `README.md` drift governance that keeps docs faithful to current disk reality.

`prod-skills` builds on these ideas with production-maintenance hardening: EGM-inspired tiered doc governance, executable AST/doc invariant gates, immutable Git tree snapshot reviews, and a circuit-broken external review protocol.
