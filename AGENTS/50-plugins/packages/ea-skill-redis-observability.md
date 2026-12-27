# `ea-skill-redis-observability`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_observability.plugin:create_plugin` |
| Module dir | `ea_skill_redis_observability` |
| Source | [ea-skill-redis-observability/](../../../core/ea_tools/ea-skill-redis-observability) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-observability` -> `skills/redis-observability/SKILL.md` (guidance-only; references `references/metrics.md`, `references/commands.md`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; requires a reachable Redis server when the agent executes examples.
- Upstream Cursor plugin metadata (`.cursor-plugin/`) was removed as stale residue.
