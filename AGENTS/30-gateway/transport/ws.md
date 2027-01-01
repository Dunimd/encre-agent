# `core/encre_agent/transport/ws.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.transport` |
| Size | 1836 lines |
| Tag | — |
| `__all__` | — |
| Source | [ws.py](../../../core/encre_agent/transport/ws.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreWSHandler` | class | `class EncreWSHandler` | Per-connection handler for the Encre WebSocket protocol. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_PLUGIN_HANDLER_TIMEOUT_S`, `_ENCRYPTION_PEEK_TIMEOUT_S`, `_HANDSHAKE_PLAINTEXT_CLOSE_CODE`, `_detect_client_encryption`

## Module constants

| Name | Value |
|---|---|
| `_PLUGIN_HANDLER_TIMEOUT_S` | `30.0` |
| `_ENCRYPTION_PEEK_TIMEOUT_S` | `0.5` |
| `_HANDSHAKE_PLAINTEXT_CLOSE_CODE` | `4400` |

## Classes

### `EncreWSHandler` (HandlerBase, SessionsHandlers, RunHandlers, ChatHandlers, CommandHandlers, PermissionHandlers, SkillsHandlers, HistoryHandlers, WorkspacesHandlers, ProfileHandlers, DataCenterHandlers, AutomationHandlers, PluginHandlers, TerminalHandlers, DocumentHandlers, TeamHandlers, SettingsHandlers, EventDispatchMixin)

Visibility: **PUBLIC** · Per-connection handler for the Encre WebSocket protocol.

| Field | Type | Default |
|---|---|---|
| `_DISPATCH` | `dict[type, Any]` | `{ClientPing: SettingsHandlers._h_ping, ClientListModels: SettingsHandlers._h_lis…` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_manager, config: Any=None, adapter_manager=None, scheduler=None, plugin_host: Any=None) -> None` | Construct a handler shared by every connection. | PUBLIC |
| `handle` | `async def handle(ws) -> None` | Own one WebSocket connection from accept until close. | PUBLIC |
| `_teardown_connection` | `async def _teardown_connection(state) -> None` | Release every resource owned by a closing connection. | INTERNAL |
| `_run_validation_handler` | `async def _run_validation_handler(ws: Any, handler: Any, msg: Any) -> None` | Run a :class:`ClientValidateModel` handler without blocking dispatch. | INTERNAL |
| `_decode_raw_data` | `def _decode_raw_data(raw: Any) -> dict \| None` | Decode one raw frame into a dict, regardless of encryption mode. | INTERNAL |
| `_plugin_ws_handlers` | `@staticmethod def _plugin_ws_handlers(plugin_host: Any) -> dict` | Read the plugin host's WS handler map defensively. | INTERNAL |
| `_lookup_plugin_ws_handler` | `def _lookup_plugin_ws_handler(message_type: str, plugin: str='') -> Any` | Resolve a plugin-registered handler for one custom message type. | INTERNAL |
| `_emit_plugin_ui_result` | `async def _emit_plugin_ui_result(ws, plugin_data: dict[str, Any], result: Any) -> None` | Return a plugin handler's result to the client as ``plugin_ui_result`` (`kind`/`plugin`/`action`/`request_id`/`ok`/`data`); `request_id` echoes the action frame so a UI can pair answers with requests. | INTERNAL |
| `_send_plugin_ui_sync` | `async def _send_plugin_ui_sync(ws) -> None` | Publish the plugin UI manifest to one connected client; providers, tool_meta and contributions sourced from a disabled plugin are omitted (builtin catalog/tool entries stay). | INTERNAL |
| `broadcast_plugin_changed` | `async def broadcast_plugin_changed(plugins: list[dict[str, Any]]) -> None` | Broadcast ``plugin_changed`` to every connected client; drops a frame whose snapshot AND ``warmup_complete`` flag match the last one sent. Payload carries ``warmup_complete`` (true after warmup; false while streaming; cached replay also sets ``cached=True``), so the renderer renders settled/cached snapshots directly and only staggers cards during live streaming. | PUBLIC |
| `bind_plugin_registry` | `def bind_plugin_registry(registry: Any) -> None` | Mirror registry lifecycle changes (agent ``manage`` installs/uninstalls/enable toggles) to every client through a thread-safe listener; bound before discovery so each verified plugin is pushed immediately. Cached plugin snapshots are replayed only while warmup is incomplete and never overwrite the live snapshot. | PUBLIC |
| `_schedule_plugin_change` | `def _schedule_plugin_change(registry: Any) -> None` | Coalesce a burst of registry mutations into one 50ms rebroadcast task with a trailing pending pass so no newly registered plugin is dropped. | INTERNAL |
| `_push_plugin_change` | `async def _push_plugin_change(registry: Any) -> None` | Push the settled lifecycle snapshot followed by a fresh ``plugin_ui_sync``. | INTERNAL |
| `_pending_plugin_payload` | `def _pending_plugin_payload() -> list[dict[str, Any]]` | Collect third-party plugins awaiting user confirmation. | INTERNAL |
| `_send_plugin_pending` | `async def _send_plugin_pending(ws) -> None` | Send the pending-plugin confirmation list to one client. | INTERNAL |
| `broadcast_plugin_confirm_request` | `async def broadcast_plugin_confirm_request() -> None` | Broadcast the pending-plugin confirmation list to every client. | PUBLIC |
| `broadcast_plugin_ui_sync` | `async def broadcast_plugin_ui_sync() -> None` | Re-send the plugin UI manifest and tool metadata to every client. | PUBLIC |
| `broadcast_event` | `async def broadcast_event(event_type: str, payload: dict[str, Any]) -> None` | Broadcast a custom event frame to every connected client; the shared payload is encoded once and fanned out through each connection's outbox. | PUBLIC |
| `_provider_attr` | `@staticmethod def _provider_attr(provider: Any, key: str, default: Any='') -> Any` | Read one field from a provider entry, tolerant of both shapes. | INTERNAL |
| `_truncate_name` | `@staticmethod def _truncate_name(text: str) -> str` | Clamp a generated or manual title proportionally to its script. | INTERNAL |
| `_auto_name_session` | `async def _auto_name_session(session: Any, first_user_msg: str) -> str` | Generate a concise session title from the user's first message. | INTERNAL |
| `_auto_name_and_rename` | `async def _auto_name_and_rename(session: Any, prompt: str) -> None` | Generate a session title in the background (fire-and-forget). | INTERNAL |
| `_broadcast_session_renamed` | `async def _broadcast_session_renamed(session_id: str, new_name: str) -> None` | Announce a session rename to every client and refresh the snapshot. | INTERNAL |



Plugin change pushes coalesce UI/tool sync (250ms quiet window) separately from lifecycle snapshots, and plugin-state cache writes coalesce on a trailing background task (350ms) so discovery bursts never block the event loop on disk I/O.

<!-- sandbox-cli-grants -->
## `plugin_configure` dispatch

- Dispatch table maps `ClientPluginConfigure` to `PluginHandlers._h_plugin_configure`.

## Agent task-center route

`ClientGetAgentTasks` is mapped to `TeamHandlers._h_get_agent_tasks` alongside `ClientGetTeam`.

## Firmiana watch route

`ClientFirmianaWatch` is mapped in `_DISPATCH` to `FirmianaHandlers._h_firmiana_watch`; the server reply type `firmiana_watch` carries the watch result or error.
