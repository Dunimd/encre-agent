# `ea-tool-github`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_github.plugin:create_plugin` |
| Module dir | `ea_tool_github` |
| Source | [ea-tool-github/](../../../core/ea_tools/ea-tool-github) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_GitHubPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `github` -> `skills/github/SKILL.md` (frontmatter `metadata.requires.bins: [gh]`, `cliHelp: "gh --help"`)

## Permissions

- `process_spawn = ["gh", "git", "ssh"]` — required for CLI governance; disabled switch or non-whitelisted program is refused before spawn.
- `network = ["api.github.com", "github.com", "*.github.com", "*.githubusercontent.com", "*.githubassets.com"]`; `network_listen = ["127.0.0.1:*"]`.
- `file_read` / `file_write` cover GitHub CLI config/cache/state roots on Windows, macOS and Linux plus git config roots.
- `environment` allows only GitHub/git variables through secret scrubbing (`GH_TOKEN`, `GITHUB_TOKEN`, `GH_HOST`, `PATH`, `HOME`, ...).
- `plugin.py` imports `EncrePlugin` and `SkillPlugin` from `encre.pluginapi` (SDK-only).

## Requirements

- Unified GitHub CLI tool: every GitHub operation goes through the official `gh` CLI via the `github` skill; the REST `github` tool function and the separate `ea-tool-gh-cli` package were merged into this package.
- `requires_bins = ["gh"]`; activation bootstraps the official CLI when missing (`winget install --id GitHub.cli` on `win32`, `brew install gh` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- `env = {"GH_PROMPT_DISABLED": "1"}` for non-interactive child processes.
- Co-creators: `author = "GitHub"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`.
