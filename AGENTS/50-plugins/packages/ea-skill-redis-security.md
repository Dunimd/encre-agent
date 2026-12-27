# `ea-skill-redis-security`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_redis_security.plugin:create_plugin` |
| Module dir | `ea_skill_redis_security` |
| Source | [ea-skill-redis-security/](../../../core/ea_tools/ea-skill-redis-security) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `redis-security` -> `skills/redis-security/SKILL.md` (guidance-only; references `references/auth.md`, `references/acls.md`, `references/network.md`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; applies to any Redis deployment the agent configures or audits.
- Upstream Cursor plugin metadata (`.cursor-plugin/`) was removed as stale residue.
