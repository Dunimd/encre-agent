# `ea-skill-travel-destination`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_destination.plugin:create_plugin` |
| Module dir | `ea_skill_travel_destination` |
| Source | [ea-skill-travel-destination/](../../../core/ea_tools/ea-skill-travel-destination) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-destination` -> `skills/travel-destination/SKILL.md` (frontmatter `aliases: [destination, attractions, poi, things-to-do]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-itinerary`, `travel-transit`, `travel-weather`, `travel-hotels`, `travel-visa`.
