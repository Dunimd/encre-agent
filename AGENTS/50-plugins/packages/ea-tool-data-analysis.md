# `ea-tool-data-analysis`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_data_analysis.plugin:create_plugin` |
| Module dir | `ea_tool_data_analysis` |
| Source | [ea-tool-data-analysis/](../../../core/ea_tools/ea-tool-data-analysis) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `data-analysis` -> `skills/data-analysis/SKILL.md` (auto-activates on `.xlsx` / `.xls` / `.csv`; runs `scripts/analyze.py`, which auto-installs `duckdb` and `openpyxl`)

## Requirements

- No external CLI binary; `requires_bins` / `bootstrap` are empty.
- `skills/data-analysis/scripts/analyze.py` installs `duckdb` and `openpyxl` via pip on first use; Excel loading also runs DuckDB `INSTALL spatial`, so the first run needs network access.
