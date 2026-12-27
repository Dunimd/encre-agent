# `ea-skill-redis-core`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_core.plugin:create_plugin` |
| Module dir | `ea_skill_redis_core` |
| Source | [ea-skill-redis-core/](../../../core/ea_tools/ea-skill-redis-core) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-core` -> `skills/redis-core/SKILL.md` (guidance-only; references `references/choose-data-structure.md`, `references/key-naming.md`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; requires a reachable Redis server when the agent executes examples.
- Upstream Cursor plugin metadata (`.cursor-plugin/`) and evaluation baselines (`evals/`) were removed as stale residue.
