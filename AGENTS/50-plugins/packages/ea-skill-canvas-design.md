# `ea-skill-canvas-design`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_canvas_design.plugin:create_plugin` |
| Module dir | `ea_skill_canvas_design` |
| Source | [ea-skill-canvas-design/](../../../core/ea_tools/ea-skill-canvas-design) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `canvas-design` -> `skills/canvas-design/SKILL.md` (bundles `canvas-fonts/` display typefaces; renders PNG with Pillow and PDF with ReportLab via `bash`)

## Requirements

- No external CLI bootstrap. Pillow ships with Encre Agent's Python environment; ReportLab is installed on demand (`python -m pip install --user reportlab`).

