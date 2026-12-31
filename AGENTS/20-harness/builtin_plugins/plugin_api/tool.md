# `harness/encre/builtin_plugins/plugin_api/tool.py`

**Purpose** — Read-only tool exposing the live plugin API to the model.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.plugin_api` |
| Size | 155 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/plugin_api/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_plugin_api_execute`

## Module constants

| Name | Value |
|---|---|
| `plugin_api_tool` | `build_tool(name='plugin_api', description="Read the live Encre plugin authoring…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_plugin_api_execute` | `async def _plugin_api_execute(**kwargs: Any) -> str` | Dispatch one plugin-API query and return a JSON reply. | INTERNAL |
