# `ea-skill-composition-patterns`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_composition_patterns.plugin:create_plugin` |
| Module dir | `ea_skill_composition_patterns` |
| Source | [ea-skill-composition-patterns/](../../../core/ea_tools/ea-skill-composition-patterns) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `composition-patterns` -> `skills/composition-patterns/SKILL.md`
  - Frontmatter: `name: composition-patterns`, `user_invocable: true`, `hidden: true`, aliases `compound-components`, `react composition`, `no-boolean-props`
  - Bundled rules: `skills/composition-patterns/rules/*.md` (7 rule files)

## Requirements

None — skill-only package, no external CLI.
