# `ea-tool-ai-code-doctor`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_ai_code_doctor.plugin:create_plugin` |
| Module dir | `ea_tool_ai_code_doctor` |
| Source | [ea-tool-ai-code-doctor/](../../../core/ea_tools/ea-tool-ai-code-doctor) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/ai-code-doctor/scripts/analyze.py`

- PUBLIC classes: —
- PUBLIC functions: `function_complexity`, `analyze_tree`, `analyze_file`, `collect_files`, `analyze`, `main`
- INTERNAL symbols: `_decision_contribution`, `_count_complexity`, `_func_display_name`, `_annotate_parents`, `_struct_sig`, `_called_name`, `_enclosing_node`, `_resolved_call_target`, `_source_segment`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `ai-code-doctor` -> `skills/ai-code-doctor/SKILL.md`
