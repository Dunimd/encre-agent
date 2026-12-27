# `ea-tool-defuddle`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_defuddle.plugin:create_plugin` |
| Module dir | `ea_tool_defuddle` |
| Source | [ea-tool-defuddle/](../../../core/ea_tools/ea-tool-defuddle) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `defuddle` -> `skills/defuddle/SKILL.md` (frontmatter `metadata.requires.bins: [defuddle]`, `cliHelp: "defuddle --help"`)

## Requirements

- `requires_bins = ["defuddle"]`; activation bootstraps the CLI when missing with `npm install -g defuddle`.
- The skill drives the CLI through the `bash` tool and falls back to `web_fetch` when the binary is unavailable.
