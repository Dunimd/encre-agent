# `core/encre_agent/protocol/handlers/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 2793 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [base.py](../../../../core/encre_agent/protocol/handlers/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `safe_pkg_name` | function | `def safe_pkg_name(name: str) -> str` | Normalise a user-provided name into a safe plugin package suffix. | PUBLIC |
| `HandlerBase` | class | `class HandlerBase` | Connection state, frame send, and session bootstrap for all mixins. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_LARGE_FRAME_CHARS`, `_json_size_hint`, `_payload_is_large`, `_close_overflowed_outbox`, `_BroadcastWs`, `_apply_session_files_dir`, `_resolve_model_window_value`, `_inject_context_windows`, `_resolve_model_context_windows`

## Classes

### `_BroadcastWs`

Visibility: **INTERNAL** · Fan-out stand-in for a single WebSocket connection.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(handler: Any) -> None` | Pin the owning handler. | PUBLIC |
| `send` | `async def send(payload: Any) -> None` | Forward one already-encrypted frame to every live connection. | PUBLIC |

### `HandlerBase`

Visibility: **PUBLIC** · Connection state, frame send, and session bootstrap for all mixins.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_manager: SessionManager, config: EncreConfig \| None=None, adapter_manager=None, scheduler=None) -> None` | Initialise handler state and register the sessions-changed callback. | PUBLIC |
| `_track_task` | `def _track_task(task: asyncio.Task[Any], bucket: set[asyncio.Task[Any]]) -> None` | Track a task in a bucket and log unhandled failures on completion. | INTERNAL |
| `_spawn_background` | `def _spawn_background(coro) -> asyncio.Task[Any]` | Spawn server-owned background work, tracked for the server's lifetime. | INTERNAL |
| `_connection_for` | `def _connection_for(ws: Any) -> ConnectionState` | Return the :class:`ConnectionState` that owns *ws*. | INTERNAL |
| `_queue_drain_blocked` | `def _queue_drain_blocked(session_id: str) -> bool` | Whether queued prompts must be held back for *session_id*. | INTERNAL |
| `_drain_desktop_entry` | `async def _drain_desktop_entry(session_id: str, entry: dict[str, Any]) -> None` | Execute one drained desktop queue entry as a full run. | INTERNAL |
| `_queue_backlog_for` | `def _queue_backlog_for(session_id: str) -> SubmitBacklog \| None` | Return the backlog that owns *session_id*'s queue. | INTERNAL |
| `_ensure_queue_listener` | `def _ensure_queue_listener() -> None` | Wire the queue-broadcast listener and durable store (idempotent). | INTERNAL |
| `_on_queue_changed` | `async def _on_queue_changed(backlog: SubmitBacklog, session_id: str) -> None` | Broadcast one conversation's queue state to every connection. | INTERNAL |
| `_broadcast_queued_run_started` | `async def _broadcast_queued_run_started(session_id: str, entry: dict[str, Any]) -> None` | Announce that a drained queue entry started running. | INTERNAL |
| `_send_topic_shards` | `async def _send_topic_shards(ws, topic: str, meta: dict \| None, items: list) -> None` | Push any large data set as one sharded topic over the WebSocket. | INTERNAL |
| `_send` | `async def _send(ws, msg_type: str, **kwargs) -> None` | Serialise any server message and hand it to the connection's writer. No session-id suppression: `firmiana-main` is an ordinary conversation and receives the same streaming, snapshot and resume frames as every session, alongside proactive `firmiana_message` frames. | INTERNAL |
| `_push_if_changed` | `async def _push_if_changed(ws: Any, key: str, msg_type: str, **kwargs: Any) -> bool` | Send an unsolicited push frame only when its payload digest differs from the last one sent under *key*. Response frames must use `_send` directly. | INTERNAL |
| `_writer_loop` | `async def _writer_loop(state: ConnectionState) -> None` | Drain one connection's outbox in order: encrypt, then write. | INTERNAL |
| `_send_direct` | `async def _send_direct(state: ConnectionState, payload: str, msg_type: str) -> None` | Write one already-serialised frame without the writer pipeline. | INTERNAL |
| `_fanout` | `def _fanout(msg_type: str, build_kwargs=None, on_error=None, **kwargs) -> None` | Serialise a broadcast once and deliver it to every live connection concurrently; slow outboxes disconnect only their own connection. | INTERNAL |
| `_schedule_fanout` | `def _schedule_fanout(state: ConnectionState, coro: Any, msg_type: str, on_error=None) -> None` | Schedule one fan-out coroutine and track it against its target connection. | INTERNAL |
| `_fanout_prepared` | `def _fanout_prepared(states: list[ConnectionState], payload: str, msg_type: str, on_error=None) -> None` | Deliver an already-serialised frame to each recipient's outbox. | INTERNAL |
| `_fanout_shared_large` | `async def _fanout_shared_large(states: list[ConnectionState], msg_type: str, kwargs: dict[str, Any], on_error=None) -> None` | Encode an oversized shared broadcast off-loop, then fan it out. | INTERNAL |
| `_drop_connection` | `def _drop_connection(ws: Any) -> None` | Remove a dead socket from the connection registry. | INTERNAL |
| `_spec_engine_for` | `def _spec_engine_for(session_or_sid: Any) -> EncreSpecEngine` | Return the spec engine owned by *session_or_sid* (created on first use). | INTERNAL |
| `_resolve_spec_engine` | `def _resolve_spec_engine(session_id: str \| None)` | Resolve the spec engine bound to *session_id*. | INTERNAL |
| `_resolve_loop` | `def _resolve_loop(session_id: str \| None)` | Resolve the live agent loop bound to *session_id* (or None). | INTERNAL |
| `_discard_unsent_mode` | `def _discard_unsent_mode(session) -> bool` | Drop a mode that was persisted before any message was ever sent. | INTERNAL |
| `_session_mode_payload` | `def _session_mode_payload(session) -> dict[str, Any]` | Persisted mode/pause/drive for a ``session_ready`` frame. | INTERNAL |
| `_mode_elapsed_sync` | `def _mode_elapsed_sync(meta: dict, paused: bool \| None=None) -> int` | The MSM's persisted, backend-authoritative clock. | INTERNAL |
| `_send_session_mode` | `async def _send_session_mode(ws, session) -> None` | Send mode_changed for the session's persisted mode (if any). | INTERNAL |
| `_goal_round_cap` | `def _goal_round_cap(session) -> int` | Turn cap for goal mode's one-sentence auto drive. | INTERNAL |
| `_ensure_fixed_drive` | `def _ensure_fixed_drive(session, mode: str, goal_prompt: str='') -> None` | Install the mode's fixed drive (goal: auto sentence, spec: file). | INTERNAL |
| `_apply_mode` | `async def _apply_mode(ws, session, mode: str, prompt: str \| None=None) -> str` | Apply a slash-command mode transition through the single entry point. | INTERNAL |
| `_dismiss_pending_review` | `async def _dismiss_pending_review(ws, session, prev_mode: str) -> None` | Resolve a still-pending spec review because its mode closed. | INTERNAL |
| `_restore_persisted_mode` | `def _restore_persisted_mode(session) -> None` | Re-apply a session's persisted slash-command mode after reload. | INTERNAL |
| `_send_session_command` | `async def _send_session_command(ws, session) -> None` | Send command_changed for the session's persisted command (if any). | INTERNAL |
| `_apply_command` | `async def _apply_command(ws, session, name: str, prompt: str='', icon: str='', title: str='') -> None` | Apply a slash-command activation or clear through the single entry point. | INTERNAL |
| `_restore_persisted_command` | `def _restore_persisted_command(session) -> None` | Re-apply a session's persisted slash command after reload. | INTERNAL |
| `_renderer_session_messages` | `@staticmethod def _renderer_session_messages(session: Any) -> list[dict[str, Any]]` | Return visible history without dropping renderer-only tool IDs. | INTERNAL |
| `_load_sub_agent_transcript` | `def _load_sub_agent_transcript(session_id: str) -> tuple[Any, list[dict[str, Any]]] \| None` | Load one persisted sub-agent run once, cached by directory mtime: host-routed session ids (e.g. Firmiana `autonomy-*` under `<data>/firmiana/`) use `session_storage_key`, other runs use `<data>/sub_agents/<sid>/`; canonical reader shared by automation history and the breadcrumb transcript viewer. | INTERNAL |
| `_resolve_startup_mode` | `def _resolve_startup_mode() -> str` | Resolve startup_session_mode: settings.json takes priority over config default. | INTERNAL |
| `_resolve_startup_behavior` | `def _resolve_startup_behavior() -> str` | Resolve startup_session_behavior: settings.json takes priority over config default. | INTERNAL |
| `_get_or_create_session` | `def _get_or_create_session()` | Lazily create a session on first use or after a new-session request. | INTERNAL |
| `_touch_active_session` | `def _touch_active_session() -> None` | Refresh the idle-cleanup clock for the resident `_current_session_id` only; read-only/control handlers use this instead of `_get_or_create_session()` so they never mint a hidden persisted session. | INTERNAL |
| `_build_tools_info` | `@staticmethod def _build_tools_info(info: Any) -> dict[str, Any]` | Snapshot of tool catalog for the client UI. | INTERNAL |
| `_apply_panel_settings` | `@staticmethod def _apply_panel_settings(cd: dict[str, Any], panel_config: Any) -> None` | Overlay process-global panel fields onto a config payload, build `ui_settings`, and merge the `plugin_config` group. | INTERNAL |
| `_build_config_data` | `def _build_config_data(info) -> dict[str, Any]` | Build the full config_data payload (CPU-heavy, run in a worker), including the `ui_settings` settings-panel bag. | INTERNAL |
| `_push_all_data` | `async def _push_all_data(ws) -> None` | Unified full-data push (config+models, sessions, workspaces). | INTERNAL |
| `_send_plane` | `async def _send_plane(ws, name: str, kwarg: str, payload: Any) -> None` | Send one list/dict plane, sharding large lists. | INTERNAL |
| `_send_config_patch` | `async def _send_config_patch(ws, info, before: dict[str, Any]) -> dict[str, Any] \| None` | Diff the config snapshot against *before*, push only the delta, and return it for panel relay. | INTERNAL |
| `_broadcast_panel_settings` | `async def _broadcast_panel_settings(source_ws: Any, patch: dict[str, Any] \| None) -> None` | Forward only `ui_settings` to other desktop connections, omitting language for workspace overrides. | INTERNAL |
| `_cancel_current_task` | `def _cancel_current_task(state: ConnectionState) -> None` | Cancel the running agent task for the current session on disconnect via `SessionManager.force_kill_session(timeout=0.0, finalize=True)` (single cancel/finalize chain). | INTERNAL |
| `broadcast_gateway_status` | `def broadcast_gateway_status(status: dict) -> None` | Called by :class:`encre_agent.gateway.run.GatewayRunner` when adapter state changes. | PUBLIC |
| `_poll_wechat_scan` | `async def _poll_wechat_scan(ws, adapter, qrcode_token: str, platform: str='weixin') -> None` | Poll platform QR code status in background and notify frontend. | INTERNAL |
| `_persist_config` | `def _persist_config(info: Any) -> None` | Persist the whole configuration through the single writer; adapter credentials and every key in `config_store.PANEL_SETTING_KEYS` are synced from `_default_config` first so a stale session snapshot cannot erase a fresher panel value (including proxy settings) on disk. Project-owned keys (`language`, `system_prompt`, `permission_mode`, `max_turns`, `sandbox_posture`) are restored from `_default_config` before writing so a workspace session cannot leak its overrides into the global store. | INTERNAL |
| `_load_mcp_servers` | `@staticmethod def _load_mcp_servers(path: str) -> list[dict[str, Any]]` | Load MCP servers from `mcp.json` objects, the config-store `{"mcp_servers": [...]}` group list, or a bare list; ignores internal built-in MCP names (`exa`) left by legacy generated-package configs. | INTERNAL |

`_build_config_data()` calls `_apply_panel_settings()` with `_default_config` (falling back
to the requested session only when no default exists), so reopening an older session cannot
resurrect stale process-global UI values. The helper builds `cd["ui_settings"]` from
`PANEL_SETTING_KEYS`, updates the legacy top-level fields with the same values, and merges
the whole `plugin_config` group into the bag. It also parses local `~/.ssh/config` into
`cd["ssh_local_hosts"]` and `ui_settings["ssh_local_hosts"]` (always present, `{}` on
failure) so the desktop SSH panel can list local aliases alongside saved `ssh_hosts`; this
value is never persisted by `configure`. Empty values are omitted except for
`network_proxy_*` and `ssh_*`, where an empty string is an intentional clear and must be
pushed to every renderer. The explicit `get_config` exception fallback uses the same helper.
`_send_config_patch()` diffs the resulting snapshots, so incremental patches carry the
same bag shape as full `config_data` frames.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `safe_pkg_name` | `def safe_pkg_name(name: str) -> str` | Normalise a user-provided name into a safe plugin package suffix. | PUBLIC |
| `_close_overflowed_outbox` | `async def _close_overflowed_outbox(state: ConnectionState, queue_size: int) -> None` | Disconnect a slow consumer whose outbox overflowed instead of blocking producers. | INTERNAL |
| `_enqueue_outbox` | `async def _enqueue_outbox(state: ConnectionState, payload: str, already_encrypted: bool, *, on_overflow=None) -> bool` | Queue one frame without blocking producers behind a slow consumer; overflow disconnects the lagging connection with code 4408. | INTERNAL |
