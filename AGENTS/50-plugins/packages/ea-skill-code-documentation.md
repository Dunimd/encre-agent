# `ea-skill-code-documentation`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_code_documentation.plugin:create_plugin` |
| Module dir | `ea_skill_code_documentation` |
| Source | [ea-skill-code-documentation/](../../../core/ea_tools/ea-skill-code-documentation) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `code-documentation` -> `skills/code-documentation/SKILL.md` (uses `file_read`, `glob`, `grep`, `file_write`; saves docs into the project/workspace)
