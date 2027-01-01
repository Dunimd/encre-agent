# `ea-tool-skill-creator`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_skill_creator.plugin:create_plugin` |
| Module dir | `ea_tool_skill_creator` |
| Source | [ea-tool-skill-creator/](../../../core/ea_tools/ea-tool-skill-creator) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/skill-creator/scripts/quick_validate.py`

- PUBLIC classes: —
- PUBLIC functions: `validate_skill`
- INTERNAL symbols: —
- Visibility: **INTERNAL** to the bundled skill; checks baseline and Encre skill frontmatter keys.

### `skills/skill-creator/scripts/package_skill.py`

- PUBLIC classes: —
- PUBLIC functions: `should_exclude`, `package_skill`, `main`
- INTERNAL symbols: —
- Visibility: **INTERNAL** to the bundled skill; validates then creates a `.skill` zip archive.

### `skills/skill-creator/scripts/utils.py`

- PUBLIC classes: —
- PUBLIC functions: `parse_skill_md`
- INTERNAL symbols: —
- Visibility: **INTERNAL** to the bundled skill.

### `skills/skill-creator/scripts/aggregate_benchmark.py`

- PUBLIC classes: —
- PUBLIC functions: `calculate_stats`, `load_run_results`, `aggregate_results`, `generate_benchmark`, `generate_markdown`, `main`
- INTERNAL symbols: —
- Visibility: **INTERNAL** to the bundled skill.

### `skills/skill-creator/scripts/generate_report.py`

- PUBLIC classes: —
- PUBLIC functions: `generate_html`, `main`
- INTERNAL symbols: —
- Visibility: **INTERNAL** to the bundled skill.

### `skills/skill-creator/eval-viewer/generate_review.py`

- PUBLIC classes: `ReviewHandler`
- PUBLIC functions: `get_mime_type`, `find_runs`, `build_run`, `embed_file`, `load_previous_iteration`, `generate_html`, `main`
- INTERNAL symbols: `_find_runs_recursive`
- Visibility: **INTERNAL** to the bundled skill.

## Skills

- `skill-creator` -> `skills/skill-creator/SKILL.md`
