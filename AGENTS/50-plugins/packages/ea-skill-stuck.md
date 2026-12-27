# `ea-skill-stuck`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_stuck.plugin:create_plugin` |
| Module dir | `ea_skill_stuck` |
| Source | [ea-skill-stuck/](../../../core/ea_tools/ea-skill-stuck) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `stuck` -> `skills/stuck/SKILL.md` (frontmatter `aliases: [unstuck, recover, diagnose-loop, self-fix]`, `context: inline`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the built-in file/search/terminal/memory/agent tools.
