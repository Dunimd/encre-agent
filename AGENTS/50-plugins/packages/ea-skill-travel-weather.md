# `ea-skill-travel-weather`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_weather.plugin:create_plugin` |
| Module dir | `ea_skill_travel_weather` |
| Source | [ea-skill-travel-weather/](../../../core/ea_tools/ea-skill-travel-weather) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-weather` -> `skills/travel-weather/SKILL.md` (frontmatter `aliases: [weather, forecast, packing]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, `rest_client`, and `info` tools.
- Pairs with `travel-itinerary`, `travel-destination`, `travel-flights`.
