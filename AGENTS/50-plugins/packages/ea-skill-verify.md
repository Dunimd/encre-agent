# `ea-skill-verify`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_verify.plugin:create_plugin` |
| Module dir | `ea_skill_verify` |
| Source | [ea-skill-verify/](../../../core/ea_tools/ea-skill-verify) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `verify` -> `skills/verify/SKILL.md` (frontmatter `aliases: [check, validate, test, qa]`, `when_to_use: ".py .rs .js .ts .go .java .cpp .c .h"`; six-step verification pipeline)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; uses the bundled `bash`, `test_run`, `lint_format`, `grep`, `git` tools and the project's own toolchain.
- Pairs with the `code-review` and `gen-test` skills.
