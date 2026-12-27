# `ea-skill-doc-coauthoring`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_doc_coauthoring.plugin:create_plugin` |
| Module dir | `ea_skill_doc_coauthoring` |
| Source | [ea-skill-doc-coauthoring/](../../../core/ea_tools/ea-skill-doc-coauthoring) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `doc-coauthoring` -> `skills/doc-coauthoring/SKILL.md`
  - Frontmatter: `name: doc-coauthoring`, `user_invocable: true`, `hidden: true`, `context: inline`, aliases `doc-cowriting`, `proposal-writing`, `spec-writing`

## Requirements

None — uses the built-in `file_read`, `file_write`, `web_fetch`, `grep`, and `question` tools.
