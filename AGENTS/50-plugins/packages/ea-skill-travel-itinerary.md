# `ea-skill-travel-itinerary`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_itinerary.plugin:create_plugin` |
| Module dir | `ea_skill_travel_itinerary` |
| Source | [ea-skill-travel-itinerary/](../../../core/ea_tools/ea-skill-travel-itinerary) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-itinerary` -> `skills/travel-itinerary/SKILL.md` (frontmatter `aliases: [itinerary, trip-plan, travel-plan]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-flights`, `travel-trains`, `travel-hotels`, `travel-transit`, `travel-destination`, `travel-weather`.
