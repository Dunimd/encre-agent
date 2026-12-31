# `core/encre_agent/protocol/handlers/message_ops.py`

**Purpose** — Branch-level message operations shared by protocol chat handlers.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 329 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [message_ops.py](../../../../core/encre_agent/protocol/handlers/message_ops.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MessageOpsMixin` | class | `class MessageOpsMixin` | Session-history mutation primitives for chat handlers. | PUBLIC |

## Classes

### `MessageOpsMixin`

Visibility: **PUBLIC** · Session-history mutation primitives for chat handlers.

Mixed into `ChatHandlers`. `_resolve_user_target` maps a server message id or renderer-visible user ordinal to a raw message position; an explicit `message_id` that no longer resolves fails closed (`-1`) instead of falling back to the ordinal. `_edit_message` commits a pre-edit rollback checkpoint, restores snapshots only for files exclusively owned by removed turns, rewrites the target and truncates the tail, reverts manage-tool/memory history after the cut, invalidates `compacted_view`, rebuilds caches and commits/persists. `_delete_message` is the same flow for removing the target turn; with `error_only=True` (execution-error assistant message) it drops only that assistant message and refreshes runtime caches. Both paths share `_commit_history_mutation`: `turn_count` is recomputed as the surviving assistant-turn count (minimum 1), matching session rollback accounting, every removed branch also reuses exclusive snapshot restore and runtime invalidation helpers. Before persistence, edit/delete/error-only paths call `sess.allow_history_shrink()` so the save guard accepts the intentional truncation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_resolve_user_target` | `@staticmethod def _resolve_user_target(sess: Any, index: int, message_id: str) -> int` | Resolve a renderer-visible user-message locator to a raw position. | INTERNAL |
| `_edit_message` | `async def _edit_message(session: Any, index: int, new_content: str, message_id: str='') -> None` | Rewrite one user message and discard every turn after it. | INTERNAL |
| `_delete_message` | `async def _delete_message(session: Any, index: int, message_id: str='', *, error_only: bool=False) -> None` | Drop one user message together with every turn after it, or with `error_only=True` drop only the targeted assistant error message. | INTERNAL |
