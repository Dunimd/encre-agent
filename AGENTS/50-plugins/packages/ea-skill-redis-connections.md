# `ea-skill-redis-connections`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_connections.plugin:create_plugin` |
| Module dir | `ea_skill_redis_connections` |
| Source | [ea-skill-redis-connections/](../../../core/ea_tools/ea-skill-redis-connections) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-connections` -> `skills/redis-connections/SKILL.md` (references `references/pooling.md`, `pipelining.md`, `blocking.md`, `client-cache.md`, `timeouts.md`; pooling/multiplexing, pipelining, SCAN, RESP3 caching, timeouts)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; guidance-only skill.
