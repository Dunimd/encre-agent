# `ea-skill-academic-paper-review`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_academic_paper_review.plugin:create_plugin` |
| Module dir | `ea_skill_academic_paper_review` |
| Source | [ea-skill-academic-paper-review/](../../../core/ea_tools/ea-skill-academic-paper-review) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `academic-paper-review` -> `skills/academic-paper-review/SKILL.md` (writes the final review to a workspace Markdown file with `file_write`; uses `web_search`/`web_fetch`)
