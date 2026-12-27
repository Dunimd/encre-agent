# `ea-skill-market-research`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_market_research.plugin:create_plugin` |
| Module dir | `ea_skill_market_research` |
| Source | [ea-skill-market-research/](../../../core/ea_tools/ea-skill-market-research) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `market-research` -> `skills/market-research/SKILL.md` (frontmatter `argument_hint`, `hidden: true`; seven research rules, four research modes, research brief template)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; the skill relies on the bundled `web_search`, `web_fetch`, and `file_write` tools.
