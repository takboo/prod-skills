# Agent Working Rules (`prod-skills`)

1. **Authority & EGM Discipline**:
   - [README.md](README.md), [docs/README.md](docs/README.md), and [docs/workflow.md](docs/workflow.md) are the authoritative L1 docs (following **EGM / Engineering Goldfish Memory**: verified current disk reality only, zero historical assumptions).
   - Preserve [README.zh-CN.md](README.zh-CN.md) and existing harness adapter guides under `docs/adapters/` when updating documentation.
2. **Self-Contained & Harness-Agnostic Skills**:
   - Every skill under `skills/<name>/` must remain self-contained so single-skill `npx skills add takboo/prod-skills --skill <name>` works standalone with all required scripts and templates inside that skill's folder.
   - The 7 core skills (`repo-bootstrap`, `grill-to-plan`, `repro-first-bugfix`, `blast-radius-audit`, `egm-settle`, `verify-by-matrix`, `delivery-gate`) must stay harness-agnostic and free of business-specific terms (verified by `tests/test_skill_install_e2e.py`).
3. **Zero-Dependency Runtime & Security Boundaries**:
   - `skills/delivery-gate/scripts/ext-review` and `skills/delivery-gate/scripts/delivery-policy` must use Python 3 stdlib only; `ext-review` must remain fail-closed on unverified backends, symlinks, unsafe permissions, and isolation flags.
   - `skills/repo-bootstrap/assets/gates/check-docs.mjs` must remain zero-npm-dependency Node.js.
   - Do not add runtime dependencies or install packages without explicit user approval.
4. **Minimal Attack Surface & Verification**:
   - Reproduce defects before editing, apply minimal root-cause fixes, and revert falsified hypotheses before trying another approach.
   - Run the applicable verification matrix commands in [docs/workflow.md](docs/workflow.md) before every commit. Never push, tag, or publish without explicit user approval.
