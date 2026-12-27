# `ea-skill-gen-test`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_gen_test.plugin:create_plugin` |
| Module dir | `ea_skill_gen_test` |
| Source | [ea-skill-gen-test/](../../../core/ea_tools/ea-skill-gen-test) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `gen-test` -> `skills/gen-test/SKILL.md`
  - Frontmatter: `name: gen-test`, `user_invocable: true`, `hidden: true`, `context: inline`, `when_to_use: ".py .rs .js .ts .go .java"`, aliases `test`, `unittest`, `spec`

## Requirements

None — uses built-in `file_read`, `file_write`, `grep`, `glob`, `test_run`, and `lint_format` tools where available; requires the target project's test framework.
