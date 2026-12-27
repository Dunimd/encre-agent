# `ea-skill-security-best-practices`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_security_best_practices.plugin:create_plugin` |
| Module dir | `ea_skill_security_best_practices` |
| Source | [ea-skill-security-best-practices/](../../../core/ea_tools/ea-skill-security-best-practices) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `security-best-practices` -> `skills/security-best-practices/SKILL.md` (guidance-only; ten stack references under `references/`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; covers Python (Django/FastAPI/Flask), JavaScript/TypeScript (general frontend, jQuery, React, Vue, Next.js, Express), and Go.
- Upstream OpenAI/Codex agent metadata (`agents/openai.yaml`) was removed as stale residue.
