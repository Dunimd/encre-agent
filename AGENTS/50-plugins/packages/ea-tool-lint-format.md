# `ea-tool-lint-format`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_lint_format.plugin:create_plugin` |
| Module dir | `ea_tool_lint_format` |
| Source | [ea-tool-lint-format/](../../../core/ea_tools/ea-tool-lint-format) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_LintFormatPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: `LintDiagnostic`, `LintReport`
- PUBLIC functions: —
- INTERNAL symbols: `_popen_kwargs`, `_detect_toolchain`, `_parse_ruff_json`, `_summarise_diagnostics`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
