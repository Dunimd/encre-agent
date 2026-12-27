# `ea-skill-travel-flights`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_flights.plugin:create_plugin` |
| Module dir | `ea_skill_travel_flights` |
| Source | [ea-skill-travel-flights/](../../../core/ea_tools/ea-skill-travel-flights) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-flights` -> `skills/travel-flights/SKILL.md` (frontmatter `aliases: [flights, airline, flight-search]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-trains`, `travel-hotels`, `travel-transit`, `travel-visa`, `travel-weather`.
