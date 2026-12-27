# `ea-skill-travel-transit`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_transit.plugin:create_plugin` |
| Module dir | `ea_skill_travel_transit` |
| Source | [ea-skill-travel-transit/](../../../core/ea_tools/ea-skill-travel-transit) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-transit` -> `skills/travel-transit/SKILL.md` (frontmatter `aliases: [transit, navigation, directions, metro]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-hotels`, `travel-destination`, `travel-trains`, `travel-flights`.
