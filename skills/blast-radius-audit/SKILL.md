---
name: blast-radius-audit
description: >-
  Perform a read-only 5-axis blast-radius audit covering cross-module callers,
  lossless persistence, security and isolation guards, rollback and cross-repo
  boundaries, and EGM documentation anti-drift.
---

# Blast-Radius Audit

Read-only audit run before cross-module coding (risk preview) or after implementation and before `egm-settle`. Load `AGENTS.md`, `docs/workflow.md`, `docs/README.md`, and affected module `README.md` files first. **Never replace repository-specific `AGENTS.md` red lines with generic defaults.**

## 5-Axis Audit Checklist

1. **Cross-module callers**:
   - Trace all callers of modified shared types, HTTP/RPC/MCP schemas, CLI flags, and exit codes outside the immediate diff.
2. **Persistent data & transaction safety**:
   - Verify schema and state evolutions are backward-compatible and lossless in place; never wipe registered production tables.
   - Confirm synchronous DB transactions never await network or external I/O.
3. **Security, permissions & physical/listener isolation**:
   - Trace every object-level guard mandated by `AGENTS.md` (resource fences, ownership/identity checks, destructive-API parameter bans, listener/socket isolation, strict TLS verification).
4. **Rollback & cross-repo ownership boundaries**:
   - State concrete, actionable rollback steps for the change.
   - Verify no deployment, host-ops, or out-of-repo actions leaked across ownership boundaries declared in `AGENTS.md`.
5. **EGM documentation & anti-drift check**:
   - Verify touched L1 docs (`README.md`, `docs/runbooks/`, `docs/workflow.md`) match disk verbatim with zero dead links, stale symbol references, or historical chronicles.
   - Confirm L1 docs state only verified contracts and gate-enforced thresholds — never unverified point-in-time snapshots (e.g., "currently N tests" or "~XX KiB").
   - Confirm neither `docs/backlog.md` nor exploratory `docs/design/rfc-*.md` files were treated as authoritative implementation specs.

Language: Reply in the user's language; match the target repository's existing documentation language.
