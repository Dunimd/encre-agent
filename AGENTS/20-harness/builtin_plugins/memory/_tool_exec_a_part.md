# `harness/encre/builtin_plugins/memory/_tool_exec_a_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 246 lines |
| Tag | — |
| `__all__` | — |
| Source | [_tool_exec_a_part.py](../../../../harness/encre/builtin_plugins/memory/_tool_exec_a_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_memory_read_execute`, `_memory_update_execute`, `_memory_search_execute`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_memory_read_execute` | `async def _memory_read_execute(**kwargs: Any) -> str` | Memory read execute -- read one graph node with its full detail. | INTERNAL |
| `_memory_update_execute` | `async def _memory_update_execute(**kwargs: Any) -> str` | Memory update execute -- edit a node in place. | INTERNAL |
| `_memory_search_execute` | `async def _memory_search_execute(**kwargs: Any) -> str` | Memory search execute -- spreading-activation recall over the graph. | INTERNAL |
