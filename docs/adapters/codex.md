# Using `prod-skills` with OpenAI Codex CLI

`prod-skills` follows the open Agent Skills specification and installs directly into `.agents/skills/` or `~/.codex/skills/`.

## Install

```sh
# Project-local
npx skills add takboo/prod-skills

# Or user-global
cp -R skills/* ~/.codex/skills/
```

## Notes on `ext-review`

- `skills/delivery-gate/scripts/ext-review` invokes `codex exec` in strict OS read-only sandbox mode (`-s read-only --strict-config --ignore-user-config --ignore-rules`, disabling hooks, plugins, apps, `skill_mcp_dependency_install`, and project `.codex/config.toml` MCP servers).
- Ensure `codex` is installed in a trusted system directory (e.g., `/opt/homebrew/bin/codex`, `/usr/local/bin/codex`, or set `EXT_REVIEW_CODEX_BIN` to an owned, non-symlink executable).
- State and receipts are stored inside `$(git rev-parse --git-common-dir)/ext-review/uid-<uid>/` (or `${XDG_CACHE_HOME:-$HOME/.cache}/ext-review/uid-<uid>/` outside Git), never polluting the working tree.
