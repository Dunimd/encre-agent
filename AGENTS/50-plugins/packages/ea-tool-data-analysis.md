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

### `skills/data-analysis/scripts/analyze.py`

- PUBLIC functions: `compute_files_hash`, `sanitize_table_name`, `load_files`, `action_inspect`, `action_query`, `action_summary`, `main`
- INTERNAL symbols: `_configure_logging`, `_sql_ident`, `_sql_string`, `_unique_table_name`, `_unique_display_name`, `_sanitize_column_names`, `_infer_column_type`, `_create_table_from_rows`, `_load_table_rows`, `_load_excel`, `_load_csv`, `_format_sample_rows`, `_format_table`, `_export_results`
- Visibility: **INTERNAL** to the bundled skill; the CLI loads Excel/CSV files into DuckDB tables and executes inspect/query/summary/export actions offline.

## Skills

- `data-analysis` -> `skills/data-analysis/SKILL.md` (auto-activates on `.xlsx` / `.xls` / `.csv`)

## Requirements

- No external CLI binary; `requires_bins` / `bootstrap` are empty.
- Third-party Python dependencies `duckdb>=1.0,<2.0`, `openpyxl>=3.1`, and `xlrd>=2.0` are declared in `pyproject.toml` and provisioned by the Encre plugin system on install/activation; the script performs no pip installs and needs no runtime network access.
- Excel sheets are read locally via openpyxl/xlrd and inserted into DuckDB; only CSV uses DuckDB `read_csv_auto`. No `spatial` extension is used.
