# `ea-skill-newsletter-generation`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_newsletter_generation.plugin:create_plugin` |
| Module dir | `ea_skill_newsletter_generation` |
| Source | [ea-skill-newsletter-generation/](../../../core/ea_tools/ea-skill-newsletter-generation) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `newsletter-generation` -> `skills/newsletter-generation/SKILL.md` (frontmatter `aliases`, `argument_hint`; three-phase planning/research/writing workflow producing Markdown newsletters)

## Requirements

- No external CLI: `plugin.py` declares no `requires_bins` / `bootstrap`; the skill relies on the bundled `web_search`, `web_fetch`, `file_write`, `grep`, and `email` tools.
