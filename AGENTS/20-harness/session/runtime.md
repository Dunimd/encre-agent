# `harness/encre/session/runtime.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 557 lines |
| Tag | — |
| `__all__` | — |
| Source | [runtime.py](../../../harness/encre/session/runtime.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `compact_notice_anchor` | function | `def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]` | Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*. | PUBLIC |
| `compact_notice_position` | function | `def compact_notice_position(messages: list[dict[str, Any]], anchor_id: str) -> tuple[str, int]` | Resolve an anchor message/tool-result id to the owning assistant message id and canonical segment boundary at compaction time. | PUBLIC |
| `EncreSession` | class | `class EncreSession` |  | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_DIFF_BLOCK_RE` | `re.compile('```diff\\n(.+?)\\n```', re.DOTALL)` |
| `_MEMORY_FILE_REF_PREFIXES` | `('memory: ', 'read memory: ', 'deleted memory: ', 'searched memory: ')` |

## Classes

### `EncreSession` (SessionPersistence, SessionCheckpoints)

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig) -> None` |  | PUBLIC |
| `mark_messages_dirty` | `def mark_messages_dirty() -> None` |  | PUBLIC |
| `active_turn` | `@property def active_turn() -> int` | 1-based index of the turn currently running. | PUBLIC |
| `_current_user_turn` | `def _current_user_turn() -> int` | Index of the real user turn the next message belongs to. | INTERNAL |
| `add_message` | `def add_message(role: str, content: str \| list[dict[str, Any]], **kwargs: Any) -> None` |  | PUBLIC |
| `add_message_content` | `def add_message_content(role: str, blocks: list[dict[str, Any]]) -> None` | Add a message with raw content blocks (for advanced multimodal use). | PUBLIC |
| `_record_redactions` | `def _record_redactions(count: int) -> None` | Funnel replacement counts into the telemetry channel when present. | INTERNAL |
| `_sanitize_tool_calls` | `@staticmethod def _sanitize_tool_calls(tool_calls: Any) -> tuple[Any, int]` | Redact credential-shaped values from tool-call arguments for history; returns sanitized list plus replacement count. | INTERNAL |
| `record_tool_resume_step` | `def record_tool_resume_step(name: str, key: str, summary: str='') -> None` | Journal one completed tool step into the turn-resume checkpoint. | PUBLIC |
| `record_llm_attempt` | `def record_llm_attempt(model: str, status: str, error: str='') -> None` | Journal one model-call attempt into the turn-resume checkpoint. | PUBLIC |
| `clear_tool_resume` | `def clear_tool_resume() -> None` | Drop the turn-resume checkpoint (clean turn end). | PUBLIC |
| `add_tool_result` | `def add_tool_result(tool_call_id: str, content: str, is_error: bool=False, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None, client_id: str \| None=None, images: list[dict[str, str]] \| None=None) -> None` |  | PUBLIC |
| `add_artifact` | `def add_artifact(file_path: str, tool_name: str='file_write', diff_text: str='') -> dict[str, Any]` |  | PUBLIC |
| `capture_file_snapshot` | `def capture_file_snapshot(file_path: str) -> None` | Capture a file's current content BEFORE a write tool modifies it. | PUBLIC |
| `apply_file_snapshot` | `@staticmethod def apply_file_snapshot(file_path: str, b64_content: str) -> bool` | Write a base64-encoded snapshot back to *file_path*. | PUBLIC |
| `restore_file_snapshots_for_paths` | `def restore_file_snapshots_for_paths(paths: set[str]) -> int` | Write captured snapshots for *paths* back to disk and drop them. | PUBLIC |
| `restore_file_snapshots` | `def restore_file_snapshots() -> int` | Write all captured file snapshots back to disk. | PUBLIC |
| `revert_manage_ops` | `def revert_manage_ops(keep: int) -> int` | Undo manage-tool lifecycle ops recorded after the first *keep* entries. | PUBLIC |
| `revert_manage_ops_after_turn` | `def revert_manage_ops_after_turn(turn: int) -> int` | Revert every manage-tool op recorded in turns after *turn*. | PUBLIC |
| `purge_memory_after_turn` | `def purge_memory_after_turn(min_turn: int, *, inclusive: bool=False, created_after: float \| None=None) -> int` | Retire memory nodes produced by turns after *min_turn*. | PUBLIC |
| `ensure_undo_stack` | `def ensure_undo_stack() -> Any` | Return this session's LIFO undo stack, creating it lazily. | PUBLIC |
| `undo` | `async def undo() -> dict[str, Any]` | Undo the most recent write-tool file change (LIFO). | PUBLIC |
| `add_reference` | `def add_reference(tool_name: str, summary: str, icon: str='') -> dict[str, Any]` | Record a non-file tool reference (memory, MCP, web, agent, etc.). | PUBLIC |
| `rebuild_artifacts_from_messages` | `def rebuild_artifacts_from_messages() -> None` | Scan self.messages and rebuild artifacts from tool call data. | PUBLIC |
| `ensure_artifacts_from_messages` | `def ensure_artifacts_from_messages() -> None` | Rebuild artifacts only when none were persisted. | PUBLIC |
| `prune_phantom_references` | `def prune_phantom_references() -> None` | Drop references whose memory file no longer exists on disk. | PUBLIC |
| `get_branch_messages` | `def get_branch_messages(branch_id: str, *, sanitize_for_model: bool=True) -> list[dict[str, Any]]` |  | PUBLIC |
| `get_renderer_messages` | `def get_renderer_messages() -> list[dict[str, Any]]` | Return active-branch messages with renderer correlation metadata. | PUBLIC |
| `create_branch` | `def create_branch(from_branch_id: str, fork_point_message_id: str) -> BranchMeta` |  | PUBLIC |
| `retry_at_user_index` | `def retry_at_user_index(user_index: int) -> tuple[str, BranchMeta]` | Fork at the N-th user message (0-based, within the active branch context). | PUBLIC |
| `retry_assistant` | `def retry_assistant(message_id: str) -> tuple[str, BranchMeta]` |  | PUBLIC |
| `switch_branch` | `def switch_branch(branch_id: str) -> None` |  | PUBLIC |
| `is_expired` | `def is_expired() -> bool` |  | PUBLIC |
| `is_max_turns_reached` | `def is_max_turns_reached() -> bool` |  | PUBLIC |
| `get_context_messages` | `def get_context_messages() -> list[dict[str, Any]]` |  | PUBLIC |
| `apply_compacted_view` | `def apply_compacted_view(branch_id: str, view_messages: list[dict[str, Any]], upto_seq: int, *, reason: str='unknown', source_count: int=0) -> None` | Install a compaction result as the model-context overlay and persist a structured boundary (`boundary_id`, `branch_id`, `upto`, `reason`, `view_count`, `source_count`, `created_at`) on the overlay and trajectory event. | PUBLIC |
| `compaction_boundary` | `def compaction_boundary() -> dict[str, Any]` | Return the active structured compaction boundary (normalizing legacy overlays) or `{}`. | PUBLIC |
| `record_ui_notice` | `def record_ui_notice(kind: str, payload: dict[str, Any], *, notice_id: str='', anchor_id: str='', branch_id: str='') -> dict[str, Any]` | Append a UI notice (``"compact"`` only). | PUBLIC |
| `get_ui_notices` | `def get_ui_notices(branch_id: str='') -> list[dict[str, Any]]` | Return persisted UI notices for *branch_id* (active by default). | PUBLIC |
| `get_summary` | `def get_summary() -> tuple[int, str]` | Count real user turns and derive preview, excluding synthetic/compaction user messages. | PUBLIC |
| `replace_branch_messages` | `def replace_branch_messages(branch_id: str, new_messages: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `rebuild_runtime_caches` | `def rebuild_runtime_caches() -> None` |  | PUBLIC |
| `prune_derived_state` | `def prune_derived_state(min_turn: int, *, inclusive: bool=False) -> None` | Drop metadata state derived from turns at/after ``min_turn``. | PUBLIC |
| `clear_history` | `def clear_history() -> None` |  | PUBLIC |
| `estimate_tokens` | `@staticmethod def estimate_tokens(text: str) -> int` |  | PUBLIC |
| `count_messages_tokens` | `@staticmethod def count_messages_tokens(messages: list[dict[str, Any]]) -> int` |  | PUBLIC |
| `truncate_messages` | `def truncate_messages(messages: list[dict[str, Any]], max_tokens: int) -> list[dict[str, Any]]` |  | PUBLIC |
| `_truncate_to_budget` | `def _truncate_to_budget(messages: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]` |  | INTERNAL |
| `_smart_truncate_history` | `def _smart_truncate_history(messages: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]` |  | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `compact_notice_anchor` | `def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]` | Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*. | PUBLIC |

## Persistence safety fields

`__init__` seeds `_persisted_message_count` (canonical transcript size at last load/save) and `_allow_history_shrink` (armed only by explicit history rewrites); `save_to_dir` refuses destructive shrink unless the flag is armed. `load_from_dir` restores `_turn_digests` for unchanged-turn skipping.

## Phase 6.1 additions

- Rollback imports `revert_manage_op` from `encre.builtin_plugins.manage.tool` (the manage tool is now a built-in plugin).
