# `ea-skill-mongodb`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_mongodb.plugin:create_plugin` |
| Module dir | `ea_skill_mongodb` |
| Source | [ea-skill-mongodb/](../../../core/ea_tools/ea-skill-mongodb) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `mongodb` -> `skills/mongodb/SKILL.md` (with companion guides `schema.md`, `indexes.md`, `aggregation.md`, `production.md` in the same directory)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; guidance-only skill.
