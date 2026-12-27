# `ea-tool-archive`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_archive.plugin:create_plugin` |
| Module dir | `ea_tool_archive` |
| Source | [ea-tool-archive/](../../../core/ea_tools/ea-tool-archive) |

## Files and symbols

### `_shared.py`

- PUBLIC classes: `ProgressReporter`
- PUBLIC functions: `size_str`, `fmt_date`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `tool-archive` -> `skills/tool-archive.md` (agent-facing guide for the `archive` tool: actions `create` / `extract` / `list` / `info`, `format` / `compression` / `level`)

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_ArchivePlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
