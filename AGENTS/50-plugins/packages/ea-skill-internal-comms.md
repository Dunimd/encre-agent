# `ea-skill-internal-comms`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_internal_comms.plugin:create_plugin` |
| Module dir | `ea_skill_internal_comms` |
| Source | [ea-skill-internal-comms/](../../../core/ea_tools/ea-skill-internal-comms) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `internal-comms` -> `skills/internal-comms/SKILL.md` (frontmatter `resources: examples/*.md` delivers the four format guides `3p-updates.md`, `company-newsletter.md`, `faq-answers.md`, `general-comms.md`; uses `git`, `rest_client`, `email`, `file_read` for sourcing and `file_write` for the draft)
