# `core/encre_agent/protocol/handlers/history.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 761 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [history.py](../../../../core/encre_agent/protocol/handlers/history.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HistoryHandlers` | class | `class HistoryHandlers` | Conversation search, rollback log/checkout, branching and replay. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_message_text`, `_SEARCH_CACHE_LOCK`, `_SEARCH_CACHE_SESSIONS`, `_SEARCH_CACHE_MAX_CHARS`, `_turn_file_signature`, `_read_search_texts`, `_build_search_texts`

## Classes

### `HistoryHandlers`

Visibility: **PUBLIC** · Conversation search, rollback log/checkout, branching and replay.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_do_search` | `def _do_search(query: str) -> list[dict[str, Any]]` | Search all sessions by name and by message content; message search falls back to `view.json` for turn-less recovery sessions. | INTERNAL |
| `_h_search` | `async def _h_search(ws: Any, msg: ClientSearch) -> None` | Answer a conversation search request, running the disk scan off the event loop. | INTERNAL |
| `_h_rollback_log` | `async def _h_rollback_log(ws: Any, msg: ClientRollbackLog) -> None` | Return the rollback commit tree for a session. | INTERNAL |
| `_h_rollback_checkout` | `async def _h_rollback_checkout(ws: Any, msg: ClientRollbackCheckout) -> None` | Restore a session to one specific rollback commit and arm `allow_history_shrink()` before saving. | INTERNAL |
| `_h_switch_branch` | `async def _h_switch_branch(ws: Any, msg: ClientSwitchBranch) -> None` | Make a different branch of the conversation the active one. | INTERNAL |
| `_h_rollback_branch` | `async def _h_rollback_branch(ws: Any, msg: ClientRollbackBranch) -> None` | Roll back the active branch to an earlier message and arm `allow_history_shrink()` before the post-rollback save. | INTERNAL |
| `_h_replay_get_session` | `async def _h_replay_get_session(ws: Any, msg: ClientReplayGetSession) -> None` | Serve the recorded telemetry for a session to the replay viewer. | INTERNAL |

