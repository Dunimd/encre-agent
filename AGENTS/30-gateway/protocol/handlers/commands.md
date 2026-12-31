# `core/encre_agent/protocol/handlers/commands.py`

**Purpose** — Execute slash commands over the WebSocket protocol with the same
actions every endpoint exposes: session switching, model selection, stop,
compact, steer, permission decisions, status and help.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [commands.py](../../../../core/encre_agent/protocol/handlers/commands.py) |

## Manual compaction anchor metadata

`/compact` computes `anchor_message_id` / `anchor_segment_index` from the live
session messages through `compact_notice_position` when `compact_starting`
fires, sends them on both `compact_starting` and the final `compact` frame, and
reuses the authoritative notice id/anchor from `force_compact` so persisted and
live notices dedupe consistently.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CommandHandlers` | class | `class CommandHandlers` | Run one canonical slash command for the active session. | PUBLIC |

## Classes

### `CommandHandlers`

Visibility: **PUBLIC** · Run one canonical slash command for the active session.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_slash_result` | `async def _slash_result(ws: Any, command: str, ok: bool, message: str, session_id: str = '', kind: str = '') -> None` | Send the user-visible completion of one slash command. | INTERNAL |
| `_slash_sessions` | `def _slash_sessions(self) -> list[dict[str, Any]]` | Return current-channel session rows, newest first. | INTERNAL |
| `_h_slash_command` | `async def _h_slash_command(ws: Any, msg: ClientSlashCommand) -> None` | Execute one slash command for the active session. `/compact` runs `loop.force_compact(force=True)` in a tracked background `asyncio` task so the WS receive loop stays free to process `resume`/session switches while compaction runs; completion/error frames carry the originating `session_id`. | INTERNAL |

[End of file.]