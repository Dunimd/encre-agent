# `ea-tool-skill`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_skill.plugin:create_plugin` |
| Module dir | `ea_tool_skill` |
| Source | [ea-tool-skill/](../../../core/ea_tools/ea-tool-skill) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Behavior

- `tool.py::_skill_execute` calls `encre.pluginapi.ensure_cli_ready_for_skill(canonical)` before activating a skill; a CLI-backed skill whose executable is missing runs the plugin bootstrap, and missing login opens the shared plugin login card and waits for completion. Not-ready returns JSON `{activated: false, status: "not_ready", plugin, stage, readiness, error}` instead of injecting guidance. Non-CLI skills pass through unchanged.
