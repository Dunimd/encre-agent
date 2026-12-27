# `ea-skill-json-canvas`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_json_canvas.plugin:create_plugin` |
| Module dir | `ea_skill_json_canvas` |
| Source | [ea-skill-json-canvas/](../../../core/ea_tools/ea-skill-json-canvas) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `json-canvas` -> `skills/json-canvas/SKILL.md` (frontmatter `when_to_use: ".canvas"`, `auto_activate: true`; references `references/EXAMPLES.md`)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; the skill relies on the built-in `file_read`, `file_write`, and `terminal` tools.
