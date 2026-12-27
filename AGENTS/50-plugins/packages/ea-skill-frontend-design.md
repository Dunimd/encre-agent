# `ea-skill-frontend-design`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_frontend_design.plugin:create_plugin` |
| Module dir | `ea_skill_frontend_design` |
| Source | [ea-skill-frontend-design/](../../../core/ea_tools/ea-skill-frontend-design) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `frontend-design` -> `skills/frontend-design/SKILL.md`
  - Frontmatter: `name: frontend-design`, `user_invocable: true`, `hidden: true`, `context: inline`

## Requirements

None — uses built-in `file_read`, `file_write`, `grep`, `glob`, `lint_format`, `browser`, `computer`, and `deploy` tools when available.
