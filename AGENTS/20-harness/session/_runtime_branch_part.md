# `harness/encre/session/_runtime_branch_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 622 lines |
| Tag | — |
| `__all__` | — |
| Source | [_runtime_branch_part.py](../../../harness/encre/session/_runtime_branch_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_EncreSessionBranchMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.session')` |

## Classes

### `_EncreSessionBranchMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_get_next_seq` | `def _get_next_seq(branch_id: str) -> int` |  | INTERNAL |
| `get_branch_messages` | `def get_branch_messages(branch_id: str, *, sanitize_for_model: bool=True) -> list[dict[str, Any]]` |  | PUBLIC |
| `get_renderer_messages` | `def get_renderer_messages() -> list[dict[str, Any]]` | Return active-branch messages with renderer correlation metadata. | PUBLIC |
| `create_branch` | `def create_branch(from_branch_id: str, fork_point_message_id: str) -> BranchMeta` |  | PUBLIC |
| `retry_at_user_index` | `def retry_at_user_index(user_index: int) -> tuple[str, BranchMeta]` | Fork at the N-th user message (0-based, within the active branch context). | PUBLIC |
| `retry_assistant` | `def retry_assistant(message_id: str) -> tuple[str, BranchMeta]` |  | PUBLIC |
| `switch_branch` | `def switch_branch(branch_id: str) -> None` |  | PUBLIC |
| `is_expired` | `def is_expired() -> bool` |  | PUBLIC |
| `is_max_turns_reached` | `def is_max_turns_reached() -> bool` |  | PUBLIC |
| `get_context_messages` | `def get_context_messages() -> list[dict[str, Any]]` |  | PUBLIC |
| `apply_compacted_view` | `def apply_compacted_view(branch_id: str, view_messages: list[dict[str, Any]], upto_seq: int, *, reason: str='unknown', source_count: int=0) -> None` | Install a compaction result as the model-context overlay. | PUBLIC |
| `compaction_boundary` | `def compaction_boundary() -> dict[str, Any]` | Structured metadata for the active compacted view, or ``{}``. | PUBLIC |
| `_switch_round_watermark` | `def _switch_round_watermark(branch_id: str) -> tuple[int, int]` | Burst identity for model-switch coalescing. | INTERNAL |
| `_last_real_user_ts` | `def _last_real_user_ts(branch_id: str) -> float` | Timestamp of the last REAL user message in the branch. | INTERNAL |
| `record_ui_notice` | `def record_ui_notice(kind: str, payload: dict[str, Any], *, notice_id: str='', anchor_id: str='', branch_id: str='') -> dict[str, Any]` | Append a UI notice (``"compact"`` / ``"model_switch"``). | PUBLIC |
| `get_ui_notices` | `def get_ui_notices(branch_id: str='') -> list[dict[str, Any]]` | Return persisted UI notices for *branch_id* (active by default). | PUBLIC |
| `get_summary` | `def get_summary() -> tuple[int, str]` |  | PUBLIC |
| `replace_branch_messages` | `def replace_branch_messages(branch_id: str, new_messages: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `rebuild_runtime_caches` | `def rebuild_runtime_caches() -> None` |  | PUBLIC |
| `prune_derived_state` | `def prune_derived_state(min_turn: int, *, inclusive: bool=False) -> None` | Drop metadata state derived from turns at/after ``min_turn``. | PUBLIC |
| `clear_history` | `def clear_history() -> None` |  | PUBLIC |
