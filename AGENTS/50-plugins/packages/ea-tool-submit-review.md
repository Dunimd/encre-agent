# `ea-tool-submit-review`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_submit_review.plugin:create_plugin` |
| Module dir | `ea_tool_submit_review` |
| Source | [ea-tool-submit-review/](../../../core/ea_tools/ea-tool-submit-review) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SubmitReviewPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

Installable/uninstallable system-default plugin contributing only the model-facing `submit_review` tool definition. The review card UI, persisted review records, spec write gate, wake-up handling and goal/spec mode management remain in the Encre Agent harness (`encre.loop` + `encre.modes`).
