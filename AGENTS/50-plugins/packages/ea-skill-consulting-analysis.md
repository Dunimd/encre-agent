# `ea-skill-consulting-analysis`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_consulting_analysis.plugin:create_plugin` |
| Module dir | `ea_skill_consulting_analysis` |
| Source | [ea-skill-consulting-analysis/](../../../core/ea_tools/ea-skill-consulting-analysis) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `consulting-analysis` -> `skills/consulting-analysis/SKILL.md`
  - Frontmatter: `name: consulting-analysis`, two-phase workflow (framework, then report)
  - Reference: `skills/consulting-analysis/references/excerpt.md` (framework catalog, output formats, templates, checklists)

## Requirements

None — skill-only package, no external CLI. Charts use the `chart` tool when present; otherwise the report falls back to comparison tables.
