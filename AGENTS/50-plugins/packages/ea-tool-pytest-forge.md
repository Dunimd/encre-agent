# `ea-tool-pytest-forge`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_pytest_forge.plugin:create_plugin` |
| Module dir | `ea_tool_pytest_forge` |
| Source | [ea-tool-pytest-forge/](../../../core/ea_tools/ea-tool-pytest-forge) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/pytest-forge/scripts/generate_tests.py`

- PUBLIC classes: —
- PUBLIC functions: `ann_str`, `iter_params`, `ann_dummy`, `name_dummy`, `param_value`, `edge_value`, `call_args`, `make_func_target`, `make_class_target`, `extract_targets`, `gen_func_tests`, `gen_class_tests`, `build_test_file`, `read_source`, `run_pytest`, `main`, `write_report`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/pytest-forge/scripts/analyze_coverage.py`

- PUBLIC classes: —
- PUBLIC functions: `count_branches`, `make_unit`, `is_testable_method`, `extract_units`, `find_test_files`, `read_test_source`, `coverage_run`, `classify`, `build_gap_targets`, `priority_score`, `prio_tag`, `reason_text`, `write_report`, `main`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `pytest-forge` -> `skills/pytest-forge/SKILL.md`
