# `ea-skill-redis-semantic-cache`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_semantic_cache.plugin:create_plugin` |
| Module dir | `ea_skill_redis_semantic_cache` |
| Source | [ea-skill-redis-semantic-cache/](../../../core/ea_tools/ea-skill-redis-semantic-cache) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-semantic-cache` -> `skills/redis-semantic-cache/SKILL.md` (guidance-only; references `references/langcache-usage.md`, `references/best-practices.md`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; requires a Redis Cloud LangCache instance and `LANGCACHE_HOST` / `LANGCACHE_CACHE_ID` / `LANGCACHE_API_KEY` credentials.
- Python SDK path needs `pip install langcache` (optional; REST works without it).
- Upstream Cursor plugin metadata (`.cursor-plugin/`) was removed as stale residue.
