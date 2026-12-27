# `ea-tool-grep`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_grep.plugin:create_plugin` |
| Module dir | `ea_tool_grep` |
| Source | [ea-tool-grep/](../../../core/ea_tools/ea-tool-grep) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_GrepPlugin`, `_load_skill_md`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_search`, `_fmt_files_with_matches`, `_fmt_count`, `_fmt_content`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
- Search engine: `native.grep` (Encre Agent Core Rust kernel) is the only backend — no external binary, no second engine.
