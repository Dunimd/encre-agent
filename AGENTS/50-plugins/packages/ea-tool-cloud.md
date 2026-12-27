# `ea-tool-cloud`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_cloud.plugin:create_plugin` |
| Module dir | `ea_tool_cloud` |
| Source | [ea-tool-cloud/](../../../core/ea_tools/ea-tool-cloud) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `cloud` -> `skills/cloud/SKILL.md` (guidance only; no scripts, no provider API calls)

## Requirements

- No dependencies, no CLI binary; the plugin declares no `requires_bins`/`bootstrap`.
