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

### `skills/skill-creator/eval-viewer/generate_review.py`

- PUBLIC classes: `ReviewHandler`
- PUBLIC functions: `get_mime_type`, `find_runs`, `build_run`, `embed_file`, `load_previous_iteration`, `generate_html`, `main`
- INTERNAL symbols: `_find_runs_recursive`, `_kill_port`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/skill-creator/scripts/aggregate_benchmark.py`

- PUBLIC classes: —
- PUBLIC functions: `calculate_stats`, `load_run_results`, `aggregate_results`, `generate_benchmark`, `generate_markdown`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/skill-creator/scripts/generate_report.py`

- PUBLIC classes: —
- PUBLIC functions: `generate_html`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/skill-creator/scripts/improve_description.py`

- PUBLIC classes: —
- PUBLIC functions: `improve_description`, `main`
- INTERNAL symbols: `_call_claude`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `skill-creator` -> `skills/skill-creator/SKILL.md`
