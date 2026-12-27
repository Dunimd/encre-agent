# `ea-skill-redis-clustering`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_clustering.plugin:create_plugin` |
| Module dir | `ea_skill_redis_clustering` |
| Source | [ea-skill-redis-clustering/](../../../core/ea_tools/ea-skill-redis-clustering) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-clustering` -> `skills/redis-clustering/SKILL.md` (references `references/hash-tags.md` and `references/read-replicas.md`; hash tags for multi-key operations, read replicas)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; guidance-only skill.
