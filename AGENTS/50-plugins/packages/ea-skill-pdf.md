# `ea-skill-pdf`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_pdf.plugin:create_plugin` |
| Module dir | `ea_skill_pdf` |
| Source | [ea-skill-pdf/](../../../core/ea_tools/ea-skill-pdf) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `pdf` -> `skills/pdf/SKILL.md` (frontmatter `when_to_use: ".pdf"`, `auto_activate: true`; drives the bundled `pdf` tool from `ea-tool-pdf` with `read`/`extract_text`/`metadata` actions)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; the skill relies on the bundled `pdf` tool (`pdfplumber` preferred, `PyPDF2` fallback).
