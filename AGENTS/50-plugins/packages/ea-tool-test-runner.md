# `ea-tool-test-runner`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_test_runner.plugin:create_plugin` |
| Module dir | `ea_tool_test_runner` |
| Source | [ea-tool-test-runner/](../../../core/ea_tools/ea-tool-test-runner) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_TestRunnerPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: `TestRecord`, `TestReport`
- PUBLIC functions: —
- INTERNAL symbols: `_popen_kwargs`, `_detect_framework`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
