# `harness/encre/builtin_plugins/web_search/tool.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.web_search` |
| Size | 112 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/web_search/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_get_manager`, `_web_search_execute`

## Module constants

| Name | Value |
|---|---|
| `_manager` | `None` |
| `web_search_tool` | `build_tool(name='web_search', description='Search the web for up-to-date inform…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_get_manager` | `def _get_manager() -> EncreSearchManager` |  | INTERNAL |
| `_web_search_execute` | `async def _web_search_execute(**kwargs: Any) -> str` |  | INTERNAL |
