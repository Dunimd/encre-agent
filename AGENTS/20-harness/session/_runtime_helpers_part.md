# `harness/encre/session/_runtime_helpers_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 217 lines |
| Tag | — |
| `__all__` | — |
| Source | [_runtime_helpers_part.py](../../../harness/encre/session/_runtime_helpers_part.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `compact_notice_anchor` | function | `def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]` | Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*. | PUBLIC |
| `compact_notice_position` | function | `def compact_notice_position(messages: list[dict[str, Any]], anchor_id: str) -> tuple[str, int]` | Resolve an anchor message/tool-result id to the owning assistant message id and canonical segment boundary at compaction time. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DIFF_BLOCK_RE`, `_MEMORY_FILE_REF_PREFIXES`, `_memory_ref_key`, `_tool_to_icon`

## Module constants

| Name | Value |
|---|---|
| `_DIFF_BLOCK_RE` | `re.compile('```diff\\n(.+?)\\n```', re.DOTALL)` |
| `_MEMORY_FILE_REF_PREFIXES` | `('memory: ', 'read memory: ', 'deleted memory: ', 'searched memory: ')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `compact_notice_anchor` | `def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]` | Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*. | PUBLIC |
| `compact_notice_position` | `def compact_notice_position(messages: list[dict[str, Any]], anchor_id: str) -> tuple[str, int]` | Resolve an anchor message/tool-result id to the owning assistant message id and canonical segment boundary at compaction time. | PUBLIC |
| `_memory_ref_key` | `def _memory_ref_key(tool: str, summary: str) -> str` | Normalization key for memory-file reference dedup. | INTERNAL |
| `_tool_to_icon` | `def _tool_to_icon(tool_name: str) -> str` | Map a tool name to a Lucide icon for the references panel. | INTERNAL |
