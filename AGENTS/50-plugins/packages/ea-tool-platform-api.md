# `ea-tool-platform-api`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_platform_api.plugin:create_plugin` |
| Module dir | `ea_tool_platform_api` |
| Source | [ea-tool-platform-api/](../../../core/ea_tools/ea-tool-platform-api) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_PlatformApiPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- Tools: `file_api` (upload/list/retrieve/delete/download), `batch_api` (create/retrieve/list/cancel), `fine_tuning_api` (create/retrieve/list/cancel/events), `decide` (predicate/choice/score decisions)
- Calls `backend.upload_file`, `delete_file`, `download_file`, `create_batch`, `retrieve_batch`, `list_batches`, `cancel_batch`, fine-tuning methods, and `create_decision` after checking the matching capability flag.
- `decide` images are passed as `data:<mime>;base64,...` data URLs; OpenAI dialect sends `input_text` / `input_image`, System One strips the data URL prefix into raw base64.
- Visibility: all tool instances are exposed through `create_plugin().get_tools()`; helpers are internal.

## Skills

- `tool-file_api` -> `skills/tool-file_api.md`
- `tool-batch_api` -> `skills/tool-batch_api.md`
- `tool-fine_tuning_api` -> `skills/tool-fine_tuning_api.md`
- `tool-decide` -> `skills/tool-decide.md`