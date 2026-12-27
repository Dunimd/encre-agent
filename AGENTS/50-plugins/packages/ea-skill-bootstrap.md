# `ea-skill-bootstrap`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_bootstrap.plugin:create_plugin` |
| Module dir | `ea_skill_bootstrap` |
| Source | [ea-skill-bootstrap/](../../../core/ea_tools/ea-skill-bootstrap) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `bootstrap` -> `skills/bootstrap/SKILL.md` (bundles `references/conversation-guide.md`, `templates/SOUL.template.md`; saves the confirmed `SOUL.md` with `file_write`)
