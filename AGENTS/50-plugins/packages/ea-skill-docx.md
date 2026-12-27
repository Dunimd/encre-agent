# `ea-skill-docx`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_docx.plugin:create_plugin` |
| Module dir | `ea_skill_docx` |
| Source | [ea-skill-docx/](../../../core/ea_tools/ea-skill-docx) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `docx` -> `skills/docx/SKILL.md`
  - Frontmatter: `name: docx`, `user_invocable: true`, `hidden: true`, `auto_activate: true`, `context: inline`, `when_to_use: ".docx .doc"`, aliases `word`, `word-doc`

## Requirements

- The `document` tool (`ea-tool-document`) and the `python-docx` Python library.
- If `document` reports python-docx missing, run `python -m pip install python-docx` and verify with `python -c "import docx"`. No external CLI binary is declared (`requires_bins` is empty).
