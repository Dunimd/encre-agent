# `harness/encre/builtin_plugins/memory/_tool_exec_read_search.py`

**Purpose** — Read, update and search executors for the memory tools.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 261 lines |
| Tag | — |
| `__all__` | — |
| Source | [_tool_exec_read_search.py](../../../../harness/encre/builtin_plugins/memory/_tool_exec_read_search.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_memory_read_execute`, `_memory_update_execute`, `_memory_search_execute`

## Module constants

| Name | Value |
|---|---|
| `__doc__` | `'Read, update and search executors for the memory tools.'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_memory_read_execute` | `async def _memory_read_execute(**kwargs: Any) -> str` | Read one graph node with its full detail layer and metadata. | INTERNAL |
| `_memory_update_execute` | `async def _memory_update_execute(**kwargs: Any) -> str` | Memory update execute -- edit a node in place. | INTERNAL |
| `_memory_search_execute` | `async def _memory_search_execute(**kwargs: Any) -> str` | Search the graph with lexical hits first and spreading activation second. | INTERNAL |
