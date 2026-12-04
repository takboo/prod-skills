# Agent Working Rules (`prod-skills`)

1. **Authority & EGM Discipline**:
   - [README.md](README.md), [docs/README.md](docs/README.md), and [docs/workflow.md](docs/workflow.md) are the authoritative L1 docs (following **EGM / Elephant-Goldfish Model**: verified current disk reality only, zero historical assumptions).
   - Preserve [README.zh-CN.md](README.zh-CN.md) and existing harness adapter guides under `docs/adapters/` when updating documentation.
2. **Self-Contained & Harness-Agnostic Skills**:
   - Every skill under `skills/<name>/` must remain self-contained so single-skill `npx skills add takboo/prod-skills --skill <name>` works standalone with all required scripts and templates inside that skill's folder.
   - The 8 core skills (`prod-bootstrap`, `prod-grill`, `prod-repro`, `prod-audit`, `prod-settle`, `prod-verify`, `prod-gate`, `prod-ship`) must stay harness-agnostic and free of business-specific terms (verified by `tests/test_skill_install_e2e.py`).
3. **Zero-Dependency Runtime & Security Boundaries**:
   - `skills/prod-gate/scripts/ext-review` and `skills/prod-gate/scripts/delivery-policy` must use Python 3 stdlib only; `ext-review` must remain fail-closed on unverified backends, symlinks, unsafe permissions, and isolation flags.
   - `skills/prod-bootstrap/assets/gates/check-docs.mjs` must remain zero-npm-dependency Node.js.
   - Do not add runtime dependencies or install packages without explicit user approval.
4. **Minimal Attack Surface & Verification**:
   - Reproduce defects before editing, apply minimal root-cause fixes, and revert falsified hypotheses before trying another approach.
   - Run the applicable verification matrix commands in [docs/workflow.md](docs/workflow.md) before every commit. Never push, tag, or publish without explicit user approval.
5. **Default Autopilot Delivery Routing (`prod-ship`)**:
   - Non-trivial feature, refactor, and bugfix delivery defaults to [skills/prod-ship/SKILL.md](skills/prod-ship/SKILL.md): keep the main session at architectural/coordinator altitude, delegate implementation and independent read-only review separately (zero dev-to-reviewer direct loops), automatically chain `prod-audit` → `prod-settle` → `prod-verify` → `prod-gate`, and stop before commit/push unless explicitly authorized.
