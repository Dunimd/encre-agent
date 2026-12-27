# `ea-skill-refactor`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_refactor.plugin:create_plugin` |
| Module dir | `ea_skill_refactor` |
| Source | [ea-skill-refactor/](../../../core/ea_tools/ea-skill-refactor) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `refactor` -> `skills/refactor/SKILL.md` (frontmatter `aliases: [restructure, cleanup, improve]`, `context: inline`; discoverable)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; relies on the built-in file, search, test, lint and LSP tools.
