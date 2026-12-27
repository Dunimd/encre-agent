# `ea-skill-iris-development`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_iris_development.plugin:create_plugin` |
| Module dir | `ea_skill_iris_development` |
| Source | [ea-skill-iris-development/](../../../core/ea_tools/ea-skill-iris-development) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `iris-development` -> `skills/iris-development/SKILL.md` (guidance-only skill covering Redis Agent Memory: setup, auth, session events, long-term memory, promotion; references under `references/`)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`. The official `redis-agent-memory` / `@redis-iris/agent-memory` SDKs are installed in the user's target project, not by the plugin.
