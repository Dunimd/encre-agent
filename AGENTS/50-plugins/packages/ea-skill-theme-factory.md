# `ea-skill-theme-factory`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_theme_factory.plugin:create_plugin` |
| Module dir | `ea_skill_theme_factory` |
| Source | [ea-skill-theme-factory/](../../../core/ea_tools/ea-skill-theme-factory) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `theme-factory` -> `skills/theme-factory/SKILL.md` (frontmatter `context: inline`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; bundles ten theme specs in `themes/` plus the read-only `theme-showcase.pdf` catalogue.
