# `ea-skill-chargeback-assistant`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_chargeback_assistant.plugin:create_plugin` |
| Module dir | `ea_skill_chargeback_assistant` |
| Source | [ea-skill-chargeback-assistant/](../../../core/ea_tools/ea-skill-chargeback-assistant) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `chargeback-assistant` -> `skills/chargeback-assistant/SKILL.md` (no bundled network reference files; verifies current reason codes/deadlines with `web_search`/`web_fetch`)
