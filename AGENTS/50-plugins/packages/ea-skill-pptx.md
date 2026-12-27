# `ea-skill-pptx`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_pptx.plugin:create_plugin` |
| Module dir | `ea_skill_pptx` |
| Source | [ea-skill-pptx/](../../../core/ea_tools/ea-skill-pptx) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `pptx` -> `skills/pptx/SKILL.md` (frontmatter `when_to_use: ".pptx .ppt"`; drives the bundled `presentation` tool from `ea-tool-presentation` with `read`/`extract_text`/`info`/`create`/`add_slide`/`list_slides` actions)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; the skill relies on the bundled `presentation` tool (`python-pptx>=1.0`).
