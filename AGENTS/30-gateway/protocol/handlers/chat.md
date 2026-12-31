# `core/encre_agent/protocol/handlers/chat.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 562 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [chat.py](../../../../core/encre_agent/protocol/handlers/chat.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ChatHandlers` | class | `class ChatHandlers` | Interrupt, steer, answer and edit the active conversation. | PUBLIC |

## Classes

### `ChatHandlers`

Visibility: **PUBLIC** · Interrupt, steer, answer and edit the active conversation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_respond_question` | `async def _h_respond_question(ws: Any, msg: ClientRespondQuestion) -> None` | Answer a clarifying question the agent asked mid-turn. | INTERNAL |
| `_mark_cancel_reported` | `def _mark_cancel_reported(session_id: str) -> None` | Remember that this stop was already reported to the client. | INTERNAL |
| `_pause_mode_for_cancel` | `async def _pause_mode_for_cancel(ws: Any, session: Any) -> None` | A stopped session also stops its goal/spec drive state machine. | INTERNAL |
| `_cancel_local_session` | `async def _cancel_local_session(ws: Any, session: Any, *, drain_queue: bool=True) -> None` | Cancel one local-manager session's run through `SessionManager._cancel_session_runtime_sync` (no hand-rolled loop/task cancel), send `finish(cancelled)`, schedule detached teardown and kick the queue drain. | INTERNAL |
| `_finish_cancelled_session` | `async def _finish_cancelled_session(session: Any, backlog: Any, drain_queue: bool) -> None` | Settle a cancelled turn off the socket loop via `SessionManager._cancel_session_runtime(timeout=5.0, finalize=False)` (abort in-flight request, loop/task cancel, bounded unwind, telemetry), then release the slot and delegate the single finalize+save to `schedule_cancel_finalization`, plus drain. | INTERNAL |
| `_h_cancel` | `async def _h_cancel(ws: Any, msg: ClientCancel) -> None` | Abort the currently running turn for a session. | INTERNAL |
| `_h_tool_stop` | `async def _h_tool_stop(ws: Any, msg: ClientToolStop) -> None` | Abort the tool that is running right now, keeping the turn alive (`loop.request_tool_stop()` signals terminal abort events; only a loop-less session falls back to `get_bash_abort_event(sid)`). | INTERNAL |
| `_h_steer` | `async def _h_steer(ws: Any, msg: ClientSteer) -> None` | Queue a mid-turn instruction for a running session. | INTERNAL |
| `_gate_message_mutation` | `async def _gate_message_mutation(ws: Any, session: Any, operation: str) -> bool` | Refuse edit/delete while a turn is live with `busy` (+`operation`), or settle stale non-IDLE state before mutating. | INTERNAL |
| `_h_edit_message` | `async def _h_edit_message(ws: Any, msg: ClientEditMessage) -> None` | Rewrite a user message and truncate everything after it; sends the renderer projection via `messages_updated`. | INTERNAL |
| `_h_delete_message` | `async def _h_delete_message(ws: Any, msg: ClientDeleteMessage) -> None` | Delete a user message and everything after it, or an execution-error assistant message only; sends renderer projection and deletes emptied sessions via the canonical `SessionManager.delete_session` (stop + close runtime + purge). | INTERNAL |
