# `core/encre_agent/protocol/handlers/chat.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 779 lines |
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
| `_session_bash_abort_event` | `def _session_bash_abort_event(session: Any) -> asyncio.Event \| None` | Return the abort event of *session*'s running bash command. | INTERNAL |
| `_pause_mode_for_cancel` | `async def _pause_mode_for_cancel(ws: Any, session: Any) -> None` | A stopped session also stops its goal/spec drive state machine. | INTERNAL |
| `_cancel_local_session` | `async def _cancel_local_session(ws: Any, session: Any, *, drain_queue: bool=True) -> None` | Cancel one local-manager session's run and kick its queue drain. | INTERNAL |
| `_finish_cancelled_session` | `async def _finish_cancelled_session(session: Any, backlog: Any, drain_queue: bool) -> None` | Settle a cancelled turn's bookkeeping off the socket loop. | INTERNAL |
| `_h_cancel` | `async def _h_cancel(ws: Any, msg: ClientCancel) -> None` | Abort the currently running turn for a session. | INTERNAL |
| `_h_tool_stop` | `async def _h_tool_stop(ws: Any, msg: ClientToolStop) -> None` | Abort the tool that is running right now, keeping the turn alive. | INTERNAL |
| `_h_steer` | `async def _h_steer(ws: Any, msg: ClientSteer) -> None` | Queue a mid-turn instruction for a running session. | INTERNAL |
| `_h_edit_message` | `async def _h_edit_message(ws: Any, msg: ClientEditMessage) -> None` | Rewrite a user message and truncate everything after it. | INTERNAL |
| `_h_delete_message` | `async def _h_delete_message(ws: Any, msg: ClientDeleteMessage) -> None` | Delete a user message and everything after it. | INTERNAL |
| `_resolve_user_target` | `@staticmethod def _resolve_user_target(sess: Any, index: int, message_id: str) -> int` | Resolve a renderer-visible user-message locator to a raw position. | INTERNAL |
| `_edit_message` | `async def _edit_message(session: Any, index: int, new_content: str, message_id: str='') -> None` | Rewrite one user message and discard every turn after it. | INTERNAL |
| `_delete_message` | `async def _delete_message(session: Any, index: int, message_id: str='') -> None` | Drop one user message together with every turn after it. | INTERNAL |
