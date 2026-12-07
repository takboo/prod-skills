# prod-skills

> [English](README.md) | **简体中文**

**面向已有真实用户、真实生产数据与真实爆炸半径仓库的工程治理 Agent Skills 套件。**

绝大多数 AI 编程工作流为“从 0 到 1 的 Demo”优化；`prod-skills` 专为 **上线后的长期演进与维护** 而设计——让文档与磁盘代码保持一致、阻止 Agent 静默破坏生产数据或拿 Mock 冒充真机通过，并从机制上终结「为讨好评审不断打补丁 → 不断制造新 Bug」的返工死循环。

无守护进程、无重型编排框架、无数据库依赖。仅由 **8 个核心自包含 Markdown Skill**、三个可选宿主适配器（`prod-t3`、`prod-orca` 和 `prod-swarm`）、**Python 3 标准库脚本** 与 **可参数化可执行门禁模板** 组成，可无损接入任意技术栈仓库。

---

## 安装

基于开放 [Agent Skills](https://agentskills.io) 规范，支持全装或按需单装（脚本与模板随对应技能目录一起安装，无孤立顶层依赖）：

```sh
# 全量安装（兼容 Claude Code、Codex、Cursor、Antigravity / T3）
npx skills add takboo/prod-skills

# 或按需单装任意自包含技能
npx skills add takboo/prod-skills --skill prod-ship
npx skills add takboo/prod-skills --skill prod-gate
npx skills add takboo/prod-skills --skill prod-bootstrap
npx skills add takboo/prod-skills --skill prod-grill

# 或按需单装任意可选宿主适配器
npx skills add takboo/prod-skills --skill prod-t3
npx skills add takboo/prod-skills --skill prod-orca
npx skills add takboo/prod-skills --skill prod-swarm
```

**按需启用的宿主调度适配器**：全量安装仅使可选适配器（`prod-t3`、`prod-orca`、`prod-swarm`）处于可用状态，绝不会因为已安装就自动启用。可在对应宿主的用户指令或仓库 `AGENTS.md` 中显式启用一次（且须同时通过宿主归属与调度可用性校验才会生效），或在单次请求中显式调用（`$prod-t3`、已验证本机 Orca 会话中的 `$prod-orca`、或独立 Antigravity 中的 `/swarm` / `$prod-swarm`）。未启用适配器时，普通交付默认回落至宿主无关的 `prod-ship`；若显式请求的适配器未安装或在当前会话不可用，协调器会说明原因并停止，不做静默回退。默认的 `prod-gate/scripts/ext-review`（`os_readonly_sandbox`）评审通道与调度适配器相互独立，可直接与任意适配器组合使用。

也可直接软链或复制到 `~/.agents/skills/`、`~/.claude/skills/`、`~/.codex/skills/`、`~/.cursor/skills/`，或钉死在项目仓库的 `.agents/skills/` 中随 Git 共享。

---

## 核心原则

1. **策略与机制分离（Policy vs. Mechanism）**：通用 Skill 只管“怎么访谈、怎么审计、怎么验真、怎么评审”；具体业务红线与测试命令留在目标仓库的 `AGENTS.md` 与 `docs/workflow.md`。项目本地规则永远优先。
2. **证据优先于口头宣称（Proof over Prose）**：每次验收必须如实汇报命令、真实退出码、候选 Git 树 OID 与证据等级（`本地行为测试` / `浏览器 E2E` / `真实集成` / `人工验收`）。绝不用类型检查或 Mock 冒充真机/容器通过。
3. **EGM（Elephant-Goldfish Model）分层文档**：受 [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) 启发，L1 现行权威面向零历史上下文的“金鱼”读者编写——仅描述当前磁盘已验证事实（零历史流水、零未验证快照）；L2 活跃计划沉降进 L1 后在**同一提交删除**；L3 探索性 RFC 必带 `EXPLORATORY / UNVERIFIED` 横幅与退场条件。
4. **Code is Memory**：高频故障与安全红线不能只靠文字叮嘱，必须沉淀为带正/负向夹具单测的可执行门禁。
5. **防讨好死循环外审协议**：每条 `[P0]`/`[P1]` 须先经 **Repro-Before-Patch** 裁决、硬上限 **2 次自动修复尝试**（`max_fix_rounds = 2`），终态由确定性全函数推导为三终态（`APPROVED` / `APPROVED_WITH_LOGGED_WAIVERS` / `ESCALATED_TO_HUMAN`），同时堵住“讨好式打补丁”与“静默忽略真 Bug”两个极端。

---

## 交付主干（想法 → 同树验真提交）

```text
[项目初始化/升级]    [访谈与探针]             [自动驾驶交付：prod-ship]
prod-bootstrap ──▶ prod-grill           ──▶ prod-repro（委托实现 / 纵向 TDD）
(新仓建档或已有仓       │                       │
 增量升级 AGENTS.md) (存在未知外部假设?)         ▼
                    Gate A: handoff.json    prod-audit（只读 5 维影响面审计）
                    Gate B: docs/plans/         │
                    (风险门控 1 轮红队           ▼
                     计划评审)              prod-settle（L2→L1 + 删 L2）
                                            ※ 先保全 L2 原文/SHA 供外审
                                                │
                                                ▼（精确同一候选树）
                                            prod-verify ◀──▶ prod-gate
                                                                 │
                                                                 ▼
                                                   git commit（双检 HEAD^ 与 HEAD^{tree}）
```

**三级启动门槛（小改动零仪式）**：
- **自然语言默认自动驾驶路由**：对非平凡的新功能、重构或 Bug 修复，无需手动输入斜杠命令即默认路由至 `prod-ship`——主会话保持在架构/协调高度，将实现与独立只读评审分离（开发与评审零直连），自动串联 `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate`，未经明确授权前停在提交/推送边界之前。
- **Level 0（单点 Bug / 文档纠偏）**：`prod-repro` → `prod-verify`，不写 L2。若请求仅授权诊断/定位，严格在诊断边界交付证据与结论并停止，不修改生产代码。
- **Level 1（单模块清晰微调，≤ 150 行）**：对话对齐契约与 `Non-Goals` → TDD → `prod-verify` → 按需 `prod-gate`，不写 L2。
- **Level 2（跨模块 / Schema 迁移 / 外部边界）**：走完整主干 `prod-grill`（Gate A/B + 基于风险与证据条件触发的 1 轮红队计划评审；实施期间保持 L2 完整直至 `prod-settle`）→ `prod-ship`（`prod-audit` → `prod-settle` → `prod-verify` + `prod-gate`）。

---

## 核心 Skill 一览

| Skill | 职责 | 自包含脚本 / 资产 |
| :--- | :--- | :--- |
| **`prod-bootstrap`** | 面向新仓库无损初始化与已有仓库 `AGENTS.md` 增量幂等升级（原样保留已有项目红线），并配置 EGM 四层文档、改动面矩阵与可选门禁模板 | `assets/docs/*`、`assets/gates/*`、`assets/runtime/mise.toml.tmpl` |
| **`prod-grill`** | 先读 L1 再访谈（`grill-me`）→ Gate A 探针解锁（`handoff.json`）→ Gate B 生成带硬 `Non-Goals` 的 5 段式 L2 计划（实施期保持完整至 `prod-settle`）+ 基于风险与证据条件触发的 1 轮红队计划评审 | `assets/plan-L2.md.tmpl` |
| **`prod-repro`** | 改代码前先出失败复现证据（仅在无法执行运行时允许基于严格静态反例），基于风险与证据条件触发第三方第二意见诊断（聚焦区分候选根因的判别实验），严格遵守仅诊断停止边界，最小根因修复并在假设证伪时先回滚 | — |
| **`prod-audit`** | 只读 5 维影响面审计：跨模块调用方、无损持久化、安全隔离守卫、回滚与跨仓边界、EGM 防漂移 | — |
| **`prod-settle`** | 在最终外审**之前**将 L2 沉降进 L1、删 L2 与索引、巡检 L3 RFC 并按需沉淀 `Code-as-Memory` 规则 | — |
| **`prod-verify`** | 对精确候选树运行 `docs/workflow.md` 受影响矩阵行的并集，如实汇报退出码与证据等级 | — |
| **`prod-gate`** | 基于不可变 `BASE`+`TARGET_TREE` 的独立只读评审：默认 `ext-review`（`os_readonly_sandbox`）或透明编排器委托评审（`review_channel: "orchestrator_delegate"`、`isolation_level: "orchestrator_delegate_readonly"`，配已验回执与 `inspection_evidence`），四态 Repro-Before-Patch 裁决、2 次修复熔断与三终态确定性推导 | `scripts/ext-review`、`scripts/delivery-policy` |
| **`prod-ship`** | 自然语言默认自动驾驶交付协调器：主会话保持架构/协调高度，实现与独立只读评审分离（零开发↔评审直连），自动串联 `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate` 并停在提交前 | — |
| **`prod-t3`** *(可选)* | 面向 T3 Code 会话的按需调度适配器（支持原生子代理与 `delegate_task`，可与 `ext-review` 或 T3 委托评审组合） | [评审回执规范](skills/prod-t3/references/receipt.md) |
| **`prod-orca`** *(可选)* | 面向已验证本机 Orca 结构化聊天会话的按需调度适配器（托管 Orca 工作会话，可与 `ext-review` 或 Orca 委托评审组合） | [评审回执规范](skills/prod-orca/references/receipt.md) |
| **`prod-swarm`** *(可选)* | 面向独立 Antigravity App / 独立 `agy` CLI 原生 Swarm 的按需协调器适配层（禁止在 Orca 或 T3 会话中激活；零开发↔评审直连） | — |

---

## 工具链与跨 Harness 兼容性

| 组件 | 运行时依赖 | 说明 |
| :--- | :--- | :--- |
| **核心 8 个 `SKILL.md` 协议** | 无（纯 Markdown） | 原生适配 Claude Code、Codex CLI、Cursor、Antigravity / T3。协议层用精炼英文编写，自动按用户语言回复并适配目标仓文档语言。 |
| **`ext-review` 与 `delivery-policy`** | **仅 Python 3 标准库** | 零 Node.js 与第三方包依赖。`ext-review` 提供经实证的 `codex` 后端（`os_readonly_sandbox`，`--min-isolation` Fail-Closed）；`delivery-policy` 同时支持 CLI 沙盒回执与透明编排器委托评审回执（`review_channel: "orchestrator_delegate"`、`isolation_level: "orchestrator_delegate_readonly"` 与已验 `inspection_evidence`）。 |
| **`check-docs.mjs`** *(可选参考文档门禁)* | **Node.js（零 npm 依赖）** | 通过 `egm-docs.config.json` 参数化。非 Node 仓库可用系统 Node 运行，或在 `docs/workflow.md` 登记原生文档检查命令。 |
| **`check-invariants.mjs` / `design-lint.mjs`** *(可选)* | Node.js + 项目 devDeps（`@babel/parser` / `postcss`） | JS/TS/JSX AST 扫描引擎，配可插拔 `invariants.rules.mjs` 与成对正/负向夹具单测。 |

宿主适配指南：[Claude Code](docs/adapters/claude-code.md) · [Codex CLI](docs/adapters/codex.md) · [T3 Code](docs/adapters/t3-code.md)（[prod-t3](skills/prod-t3/SKILL.md)）· [Orca](skills/prod-orca/SKILL.md) · [Antigravity Swarm](skills/prod-swarm/SKILL.md)。

---

## 运行套件自测

```sh
# 零依赖安装即可运行（Python 标准库 CLI/策略测试 + 零依赖 Node 文档门禁测试）
npm run test:py
npm run test:docs

# 全量自测含 JS/TS AST 不变量测试（需安装 devDependency @babel/parser）
npm install
npm test
```

GitHub Actions（[.github/workflows/ci.yml](.github/workflows/ci.yml)）在推送或提 PR 至 `main` 时（以及手动 `workflow_dispatch`）镜像运行上述检查：`zero-install` 核心矩阵在不安装 `node_modules` 的环境下覆盖 Linux / macOS、Python `<3.11` / `>=3.11`（`3.10` / `3.12`）与 Node LTS（`22` / `26`），执行 `npm run test:py`、`npm run test:docs` 与 `check-docs.mjs`；独立的 `ast-invariants` 任务则通过 `--ignore-scripts` 安装可选 devDependency `@babel/parser` 并运行 `npm run test:js`。

---

## 致敬与灵感来源

`prod-skills` 深受以下三套优秀开源 Agent 工程工作流的启发，特此致敬：

- **Lauren Tan（`@poteto`）的 [`pstack`](https://github.com/cursor/plugins)** —— 开创了验证优先的 Playbook、*Prove It Works*、*Subtract Before You Add* 以及按需加载的轻量工程原则，让 Agent 告别“凭嘴宣称修复”。
- **Matt Pocock 的 [`mattpocock/skills`](https://github.com/mattpocock/skills)** —— 推广了小颗粒、可编辑、可组合的 Markdown Skills 与 `npx skills add` 标准分发方式，以及编码前通过 `/grill-me` 对齐需求与边界的纪律。
- **Dave Rensin / Google 的 [`google/elephant-goldfish-model`](https://github.com/google/elephant-goldfish-model)（EGM，[egm.dev](https://egm.dev)）** —— 开创了 **Elephant-Goldfish Model**（区分长上下文起草的“大象”与零历史独立审查的“金鱼”）以及目录级 `README.md` 防漂移治理思路，让文档始终忠实于磁盘现实。

`prod-skills` 在三者之上进一步强化了生产级长期维护能力：EGM 启发的分层文档治理、可执行 AST/文档不变量门禁、不可变 Git 树快照外审，以及带熔断机制的反讨好评审闭环。
