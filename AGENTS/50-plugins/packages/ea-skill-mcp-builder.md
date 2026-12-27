# `ea-skill-mcp-builder`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_mcp_builder.plugin:create_plugin` |
| Module dir | `ea_skill_mcp_builder` |
| Source | [ea-skill-mcp-builder/](../../../core/ea_tools/ea-skill-mcp-builder) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `mcp-builder` -> `skills/mcp-builder/SKILL.md` (frontmatter `metadata.requires.bins: [npm]`, `cliHelp: "npm --help"`; four-phase MCP server workflow with evaluation suite)

## Requirements

- `requires_bins = ["npm"]`; activation bootstraps Node.js/npm when missing (`winget install --id OpenJS.NodeJS.LTS` on `win32`, `brew install node` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- The MCP Inspector is executed through `npx @modelcontextprotocol/inspector`; no global install is declared.
