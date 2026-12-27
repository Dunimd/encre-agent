# `ea-skill-deep-research`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_deep_research.plugin:create_plugin` |
| Module dir | `ea_skill_deep_research` |
| Source | [ea-skill-deep-research/](../../../core/ea_tools/ea-skill-deep-research) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `deep-research` -> `skills/deep-research/SKILL.md`
  - Frontmatter: `name: deep-research`, four-phase research methodology with cross-validation

## Requirements

None — uses the built-in `web_search` and `web_fetch` tools; reports failure rather than fabricating results when they are unavailable.
