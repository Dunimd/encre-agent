# `ea-skill-data-files`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_data_files.plugin:create_plugin` |
| Module dir | `ea_skill_data_files` |
| Source | [ea-skill-data-files/](../../../core/ea_tools/ea-skill-data-files) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `data-files` -> `skills/data-files/SKILL.md`
  - Frontmatter: `name: data-files`, `user_invocable: true`, `hidden: true`, `auto_activate: true`, `context: inline`, `when_to_use: ".csv .json .jsonl .xml .yaml .yml .tsv"`

## Requirements

None — uses the built-in `bash`, `file_read`, and `file_write` tools with the Python standard library; `PyYAML`/`pandas` are optional.
