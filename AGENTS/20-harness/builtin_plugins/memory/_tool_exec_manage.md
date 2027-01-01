# `harness/encre/builtin_plugins/memory/_tool_exec_manage.py`

**Purpose** — Link, status, profile, fade and merge executors for the memory tools.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.memory` |
| Size | 373 lines |
| Tag | — |
| `__all__` | — |
| Source | [_tool_exec_manage.py](../../../../harness/encre/builtin_plugins/memory/_tool_exec_manage.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_memory_link_execute`, `_memory_status_execute`, `_profile_fields`, `_format_profile_value`, `_profile_confidence`, `_memory_profile_execute`, `_ref_list`, `_memory_fade_execute`, `_memory_merge_execute`

## Module constants

| Name | Value |
|---|---|
| `__doc__` | `'Link, status, profile, fade and merge executors for the memory tools.'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_memory_link_execute` | `async def _memory_link_execute(**kwargs: Any) -> str` | Wire a typed edge between two graph nodes. | INTERNAL |
| `_memory_status_execute` | `async def _memory_status_execute(**kwargs: Any) -> str` | Introspect the memory graph. | INTERNAL |
| `_profile_fields` | `def _profile_fields(ps: Any) -> list[str]` | Read the editable field list advertised by the active profile system. | INTERNAL |
| `_format_profile_value` | `def _format_profile_value(value: Any) -> str` | Render a profile value for tool output. | INTERNAL |
| `_profile_confidence` | `def _profile_confidence(data: dict[str, Any], field: str) -> float` | Read one field's confidence without trusting stored types. | INTERNAL |
| `_memory_profile_execute` | `async def _memory_profile_execute(**kwargs: Any) -> str` | Query or update the structured user profile. | INTERNAL |
| `_ref_list` | `def _ref_list(raw: Any) -> list[str]` | Normalise a ref argument (string or sequence) into a flat id list. | INTERNAL |
| `_memory_fade_execute` | `async def _memory_fade_execute(**kwargs: Any) -> str` | Fade nodes out of recall without deleting them, or restore them. | INTERNAL |
| `_memory_merge_execute` | `async def _memory_merge_execute(**kwargs: Any) -> str` | Fold duplicate nodes into one survivor while preserving lineage. | INTERNAL |
