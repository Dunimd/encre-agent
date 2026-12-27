# `ea-skill-travel-hotels`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_travel_hotels.plugin:create_plugin` |
| Module dir | `ea_skill_travel_hotels` |
| Source | [ea-skill-travel-hotels/](../../../core/ea_tools/ea-skill-travel-hotels) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `travel-hotels` -> `skills/travel-hotels/SKILL.md` (frontmatter `aliases: [hotels, lodging, accommodation]`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the agent's `web_search`, `web_fetch`, and `info` tools.
- Pairs with `travel-flights`, `travel-trains`, `travel-transit`, `travel-destination`, `travel-weather`.
