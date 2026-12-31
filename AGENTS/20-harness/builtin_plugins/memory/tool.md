# `harness/encre/builtin_plugins/memory/tool.py`

**Purpose** — Builtin memory tools -- native surface of the rewritten memory graph.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 680 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/memory/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_new_candidate`, `_memory_create_execute`

## Module constants

| Name | Value |
|---|---|
| `__doc__` | `"Builtin memory tools -- native surface of the rewritten memory graph.\n\nThese…` |
| `_MEMORY_UI` | `ui_dict(icon='database', label='Memory', hidden=True).as_dict()` |
| `_MEMORY_TYPES` | `_memory_types()` |
| `_LINK_RELATIONS` | `_link_relations()` |
| `memory_create_tool` | `build_tool(name='memory_create', ui=_MEMORY_UI, description="Create a durable m…` |
| `memory_read_tool` | `build_tool(name='memory_read', ui=_MEMORY_UI, description='Read one memory-grap…` |
| `memory_update_tool` | `build_tool(name='memory_update', ui=_MEMORY_UI, description='Edit an existing m…` |
| `memory_search_tool` | `build_tool(name='memory_search', ui=_MEMORY_UI, description="Search the persist…` |
| `memory_link_tool` | `build_tool(name='memory_link', ui=_MEMORY_UI, description='Wire a typed edge be…` |
| `memory_status_tool` | `build_tool(name='memory_status', ui=_MEMORY_UI, description="Introspect the mem…` |
| `memory_profile_tool` | `build_tool(name='memory_profile', ui=_MEMORY_UI, description='Read or update th…` |
| `memory_fade_tool` | `build_tool(name='memory_fade', ui=_MEMORY_UI, description='Fade memory nodes ou…` |
| `memory_merge_tool` | `build_tool(name='memory_merge', ui=_MEMORY_UI, description="Fold duplicate memo…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_new_candidate` | `def _new_candidate(content: str, significance: float, node_type: str, reason: str, keywords: list[str] \| None=None, extra_metadata: dict[str, Any] \| None=None) -> Any` | Build a judged candidate shaped exactly like the judge's output. | INTERNAL |
| `_memory_create_execute` | `async def _memory_create_execute(**kwargs: Any) -> str` | Create a memory node through the manual-commit write path. | INTERNAL |
