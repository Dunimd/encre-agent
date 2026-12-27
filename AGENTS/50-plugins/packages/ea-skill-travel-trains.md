# `ea-skill-travel-trains`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_trains.plugin:create_plugin` |
| Module dir | `ea_skill_travel_trains` |
| Source | [ea-skill-travel-trains/](../../../core/ea_tools/ea-skill-travel-trains) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-trains` -> `skills/travel-trains/SKILL.md` (frontmatter `aliases: [trains, railway, rail-pass]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-flights`, `travel-hotels`, `travel-transit`, `travel-itinerary`.
