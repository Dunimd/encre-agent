# `ea-tool-apply-patch`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_apply_patch.plugin:create_plugin` |
| Module dir | `ea_tool_apply_patch` |
| Source | [ea-tool-apply-patch/](../../../core/ea_tools/ea-tool-apply-patch) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_ApplyPatchPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_Hunk`, `_FileDiff`, `_atomic_write`, `_strip_ab_prefix`, `_split_patch_lines`, `_parse_patch`, `_count_patch_add_del`, `_detect_eol`, `_apply_hunks`, `_locate`, `_resolve`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `tool-apply-patch` -> `skills/tool-apply-patch.md` (agent-facing guide for the `apply_patch` tool: parameters `patch` / `root` / `dry_run`, atomicity, fuzzy hunk placement)
