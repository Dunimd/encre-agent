# `ea-skill-redis-search`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_search.plugin:create_plugin` |
| Module dir | `ea_skill_redis_search` |
| Source | [ea-skill-redis-search/](../../../core/ea_tools/ea-skill-redis-search) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-search` -> `skills/redis-search/SKILL.md` (guidance-only; `references/*.md` topic docs plus `references/clients/` redis-py, Jedis, RedisVL examples)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; requires Redis with the Search module (Redis 8+ built-in or RediSearch) when the agent executes commands.
- Upstream Cursor plugin metadata (`.cursor-plugin/`) was removed as stale residue.
