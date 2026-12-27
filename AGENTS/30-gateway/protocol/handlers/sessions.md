# `core/encre_agent/protocol/handlers/sessions.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 1053 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [sessions.py](../../../../core/encre_agent/protocol/handlers/sessions.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionsHandlers` | class | `class SessionsHandlers` | Session lifecycle and snapshot mixin. | PUBLIC |

## Classes

### `SessionsHandlers`

Visibility: **PUBLIC** · Session lifecycle and snapshot mixin.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_list_all_sessions` | `def _list_all_sessions(channel_filter: str \| None=None) -> list[dict[str, Any]]` | Build the unified session snapshot for one channel view; `firmiana-main` is excluded from live, index, workspace, and global-index rows. | INTERNAL |
| `_list_archived_sessions` | `def _list_archived_sessions() -> list[dict[str, Any]]` | List every archived session across both managers. | INTERNAL |
| `_broadcast_archived_sessions` | `async def _broadcast_archived_sessions() -> None` | Broadcast the current archived session list to every client. | INTERNAL |
| `_broadcast_sessions` | `def _broadcast_sessions() -> None` | Broadcast the updated session snapshot to every connected client. | INTERNAL |
| `_flush_sessions_broadcast` | `def _flush_sessions_broadcast() -> None` | Fire the coalesced session broadcast with the latest state. | INTERNAL |
| `_collect_session_broadcast_groups` | `def _collect_session_broadcast_groups() -> dict[str, list[Any]]` | Group live connections by workspace scope for one snapshot build. | INTERNAL |
| `_schedule_sessions_broadcast` | `def _schedule_sessions_broadcast(groups: dict[str, list[Any]]) -> None` | Build the per-scope session snapshots off-loop and fan them out. | INTERNAL |
| `_send_session_snapshot` | `async def _send_session_snapshot(ws: Any, channel: str, sessions: list[dict[str, Any]]) -> None` | Send one connection its scoped ``sessions_list`` snapshot, sharded. | INTERNAL |
| `_send_sessions_all_sharded` | `async def _send_sessions_all_sharded(ws: Any, normal: list[dict[str, Any]], workspace: list[dict[str, Any]]) -> None` | Push the dual-channel snapshot as one sharded ``sessions:all`` topic. | INTERNAL |
| `_h_list_sessions` | `async def _h_list_sessions(ws: Any, msg: ClientListSessions) -> None` | Return the session list for the current channel view. | INTERNAL |
| `_h_list_all_sessions` | `async def _h_list_all_sessions(ws: Any, msg: ClientListAllSessions) -> None` | Return both the normal and workspace session lists at once. | INTERNAL |
| `_h_new_session` | `async def _h_new_session(ws: Any, msg: ClientNewSession) -> None` | Create a fresh session in the current channel context. | INTERNAL |
| `_h_delete_session` | `async def _h_delete_session(ws: Any, msg: ClientDeleteSession) -> None` | Delete a session from disk and every related store. | INTERNAL |
| `_delete_session_now` | `async def _delete_session_now(session_id: str) -> tuple[bool, bool]` | Remove one session from every store, off the event loop. | INTERNAL |
| `_h_clear_all_sessions` | `async def _h_clear_all_sessions(ws: Any, msg: ClientClearAllSessions) -> None` | Delete every session in every store (storage → danger zone). | INTERNAL |
| `_h_archive_session` | `async def _h_archive_session(ws: Any, msg: ClientArchiveSession) -> None` | Archive a session so it disappears from the sidebar but stays on disk, writing the index off the event loop. | INTERNAL |
| `_h_unarchive_session` | `async def _h_unarchive_session(ws: Any, msg: ClientUnarchiveSession) -> None` | Unarchive a session so it returns to the sidebar, writing the index off the event loop. | INTERNAL |
| `_h_list_archived_sessions` | `async def _h_list_archived_sessions(ws: Any, msg: ClientListArchivedSessions) -> None` | Return the full archived session list. | INTERNAL |
| `_h_export_session` | `async def _h_export_session(ws: Any, msg: ClientExportSession) -> None` | Export one session as a Markdown document, rendered off the event loop. | INTERNAL |
| `_h_export_sessions_batch` | `async def _h_export_sessions_batch(ws: Any, msg: ClientExportSessionsBatch) -> None` | Export several sessions into one base64-encoded zip archive, built and encoded off the event loop. | INTERNAL |
| `_h_rename_session` | `async def _h_rename_session(ws: Any, msg: ClientRenameSession) -> None` | Rename a session and broadcast the refreshed snapshot. | INTERNAL |
