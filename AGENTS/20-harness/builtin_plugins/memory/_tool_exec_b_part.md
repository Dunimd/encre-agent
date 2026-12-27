# `harness/encre/builtin_plugins/memory/_tool_exec_b_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 388 lines |
| Tag | — |
| `__all__` | — |
| Source | [_tool_exec_b_part.py](../../../../harness/encre/builtin_plugins/memory/_tool_exec_b_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_memory_link_execute`, `_memory_status_execute`, `_memory_profile_execute`, `_ref_list`, `_memory_fade_execute`, `_memory_merge_execute`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_memory_link_execute` | `async def _memory_link_execute(**kwargs: Any) -> str` | Memory link execute -- wire a typed edge between two graph nodes. | INTERNAL |
| `_memory_status_execute` | `async def _memory_status_execute(**kwargs: Any) -> str` | Memory status execute -- introspect the memory graph. | INTERNAL |
| `_memory_profile_execute` | `async def _memory_profile_execute(**kwargs: Any) -> str` | Memory profile execute. | INTERNAL |
| `_ref_list` | `def _ref_list(raw: Any) -> list[str]` | Normalise a ref argument (string or sequence) into a flat id list. | INTERNAL |
| `_memory_fade_execute` | `async def _memory_fade_execute(**kwargs: Any) -> str` | Memory fade execute -- fade nodes out of recall without deleting them. | INTERNAL |
| `_memory_merge_execute` | `async def _memory_merge_execute(**kwargs: Any) -> str` | Memory merge execute -- fold duplicate nodes into one survivor. | INTERNAL |
