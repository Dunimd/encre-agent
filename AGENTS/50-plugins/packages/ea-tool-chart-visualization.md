# `ea-tool-chart-visualization`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_chart_visualization.plugin:create_plugin` |
| Module dir | `ea_tool_chart_visualization` |
| Source | [ea-tool-chart-visualization/](../../../core/ea_tools/ea-tool-chart-visualization) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `chart-visualization` -> `skills/chart-visualization/SKILL.md`

## Requirements

- Guidance skill over the `chart` tool (`ea-tool-chart`): needs `matplotlib` + `numpy` in the Python
  environment (`python -m pip install matplotlib numpy` when missing). No CLI binary, so the plugin
  declares no `requires_bins`/`bootstrap`.
