# `ea-tool-chart`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_chart.plugin:create_plugin` |
| Module dir | `ea_tool_chart` |
| Source | [ea-tool-chart/](../../../core/ea_tools/ea-tool-chart) |
| Tools | `chart` (matplotlib static renderer: line, bar, scatter, pie, histogram, area, heatmap) |
| Skills | `tool-chart` -> `skills/tool-chart.md`; `chart-visualization` -> `skills/chart-visualization/SKILL.md` |

## Files and symbols

### `_shared.py`

- PUBLIC classes: —
- PUBLIC functions: `configure_fonts`, `normalize_series`, `apply_style`, `finalize`, `save_or_encode`, `format_num`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/__init__.py`

- PUBLIC classes: —
- PUBLIC functions: `dispatch`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/area.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/bar.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/heatmap.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/histogram.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/line.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/pie.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `actions/scatter.py`

- PUBLIC classes: —
- PUBLIC functions: `render`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_ChartPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
