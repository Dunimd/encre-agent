# `ea-skill-debug`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_debug.plugin:create_plugin` |
| Module dir | `ea_skill_debug` |
| Source | [ea-skill-debug/](../../../core/ea_tools/ea-skill-debug) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `debug` -> `skills/debug/SKILL.md`
  - Frontmatter: `name: debug`, `user_invocable: true`, `hidden: true`, `context: inline`, `when_to_use: ".log .txt .err .out .traceback"`, aliases `dbg`, `diag`, `troubleshoot`

## Requirements

None — uses built-in `file_read`, `grep`, `glob`, `bash`, and `test_run` tools where available.
