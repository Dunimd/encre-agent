# `ea-tool-diff`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_diff.plugin:create_plugin` |
| Module dir | `ea_tool_diff` |
| Source | [ea-tool-diff/](../../../core/ea_tools/ea-tool-diff) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DiffPlugin`, `_PLUGIN_DIR`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_diff_execute`, `_normalise`, `_format_diff`, `_render_context`, `_render_json`, `_render_html`, `_statistics`, `_binary_diff`, `_dir_diff`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
- Diff engine: `native.diff_ops` / `native.unified_diff` (Encre Agent Core Rust kernel) own the line alignment; the module only formats those ranges.

## Tools

- `diff` — `action`: `text`, `file`, `directory`, `statistics`; inputs `text1`/`text2`, `file1`/`file2`; options `context_lines`, `ignore_case`, `ignore_whitespace`, `output_format` (`unified`, `context`, `json`, `html`).
- `resources`: `file_read` `**`; `danger_levels={"diff": "safe"}`.

## Skills

- `tool-diff` -> `skills/tool-diff.md`

## Requirements

- No external CLI binary; `requires_bins` / `bootstrap` are empty.
- Line alignment requires the compiled Encre Agent Core extension (`encre.pluginapi.native_glob`); no Python diff algorithm is used.
