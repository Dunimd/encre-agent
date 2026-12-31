# `harness/encre/hooks/system.py`

**Purpose** — Encre hook system: runtime registry & emit API.

| Field | Value |
|---|---|
| Package | `harness.encre_agent.hooks` |
| Size | 599 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../harness/encre/hooks/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreHookSystem` | class | `class EncreHookSystem` | Hook system with 20+ event types covering the full agent lifecycle. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_HANDLER_TIMEOUT_SECONDS` | `10.0` |

## Classes

### `EncreHookSystem`

Visibility: **PUBLIC** · Hook system with 20+ event types covering the full agent lifecycle.

| Field | Type | Default |
|---|---|---|
| `_ALL_EVENTS` | `tuple[HookEventType, ...]` | `('pre_tool_exec', 'post_tool_exec', 'on_tool_progress', 'pre_bash', 'on_session_…` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `enabled` | `@property def enabled() -> bool` |  | PUBLIC |
| `enabled` | `@enabled.setter def enabled(value: bool) -> None` |  | PUBLIC |
| `register_handler` | `def register_handler(event_type: HookEventType, handler: HookHandler, handler_id: str \| None=None, metadata: dict[str, Any] \| None=None) -> str` | Register a hook ``handler`` for a single ``event_type``. | PUBLIC |
| `unregister_handler` | `def unregister_handler(handler_id: str) -> bool` | Remove a previously registered handler by its id. | PUBLIC |
| `list_handlers` | `def list_handlers(event_type: HookEventType \| None=None) -> list[dict[str, Any]]` | Return metadata about registered handlers, optionally filtered by event. | PUBLIC |
| `on_event` | `def on_event(callback: callable) -> Callable[[], None]` | Register a global observer (receives every hook lifecycle event). | PUBLIC |
| `on` | `def on(event_type: HookEventType, callback: callable) -> Callable[[], None]` | Register a synchronous observer filtered to one hook event type. | PUBLIC |
| `emit_pre_tool` | `async def emit_pre_tool(tool_name: str, tool_input: dict[str, Any]) -> dict[str, Any] \| None` | Raised before a tool executes. Handlers may block or modify input. | PUBLIC |
| `emit_post_tool` | `async def emit_post_tool(tool_name: str, tool_input: dict[str, Any], tool_output: str) -> str \| None` | Raised after a tool executes. Handlers may inject extra context. | PUBLIC |
| `emit_tool_progress` | `async def emit_tool_progress(tool_name: str, status: str, detail: str='') -> None` | Raised during long-running tool execution. | PUBLIC |
| `emit_pre_bash` | `async def emit_pre_bash(command: str) -> dict[str, Any] \| None` | Raised specifically before bash commands. May block dangerous commands. | PUBLIC |
| `emit_session_start` | `async def emit_session_start() -> None` |  | PUBLIC |
| `emit_session_end` | `async def emit_session_end() -> None` |  | PUBLIC |
| `emit_checkpoint` | `async def emit_checkpoint(label: str) -> None` |  | PUBLIC |
| `emit_turn_start` | `async def emit_turn_start(turn: int) -> None` |  | PUBLIC |
| `emit_turn_end` | `async def emit_turn_end(turn: int, event_count: int=0) -> None` |  | PUBLIC |
| `emit_pre_model_request` | `async def emit_pre_model_request(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None) -> dict[str, Any] \| None` | Raised before each model API call. Handlers may modify messages or tools. | PUBLIC |
| `emit_post_model_response` | `async def emit_post_model_response(response_text: str, tool_calls_count: int) -> str \| None` | Raised after model responds. Handlers may inject feedback. | PUBLIC |
| `emit_permission_request` | `async def emit_permission_request(tool_name: str, reason: str) -> dict[str, Any] \| None` | Raised when a tool requires user permission. | PUBLIC |
| `emit_permission_response` | `async def emit_permission_response(tool_name: str, approved: bool) -> None` | Raised when user responds to a permission request. | PUBLIC |
| `emit_error` | `async def emit_error(error: Exception, context: str) -> dict[str, Any] \| None` | Raised on errors. Handlers may steer recovery by returning | PUBLIC |
| `emit_backend_error` | `async def emit_backend_error(error_message: str, provider: str) -> None` |  | PUBLIC |
| `emit_rate_limit` | `async def emit_rate_limit(provider: str, retry_after: float=0) -> None` |  | PUBLIC |
| `emit_pre_compact` | `async def emit_pre_compact(message_count: int, estimated_tokens: int) -> dict[str, Any] \| None` | Raised before context compaction. May block compaction. | PUBLIC |
| `emit_post_compact` | `async def emit_post_compact(old_count: int, new_count: int) -> None` |  | PUBLIC |
| `emit_pre_sub_agent` | `async def emit_pre_sub_agent(prompt: str, tool_names: list[str]) -> dict[str, Any] \| None` | Raised before spawning a sub-agent. May block or modify prompt. | PUBLIC |
| `emit_post_sub_agent` | `async def emit_post_sub_agent(result: str, latency_ms: float) -> str \| None` | Raised after a sub-agent finishes, exposing its result and latency. | PUBLIC |
| `emit_goal_progress` | `async def emit_goal_progress(attempt: int, status: str, message: str) -> None` |  | PUBLIC |
| `emit_file_change` | `async def emit_file_change(path: str, operation: str) -> None` | Raised when the agent writes or modifies a file. | PUBLIC |
| `emit_user_message_persisted` | `async def emit_user_message_persisted(session_id: str) -> None` | Raised when a user message has been added to the session. | PUBLIC |
| `emit_telemetry` | `async def emit_telemetry(data: dict[str, Any]) -> None` |  | PUBLIC |
| `_emit_with_modify` | `async def _emit_with_modify(event_type: HookEventType, name: str, context: dict[str, Any]) -> dict[str, Any] \| None` | Run handlers that may block or modify input. | INTERNAL |
| `_emit_with_extra` | `async def _emit_with_extra(event_type: HookEventType, name: str, context: dict[str, Any]) -> str \| None` | Run handlers that may inject extra context. | INTERNAL |
| `_handler_timeout` | `def _handler_timeout(hid: str) -> float` | Resolve the wall-clock budget for one handler invocation. | INTERNAL |
| `_handler_priority` | `def _handler_priority(hid: str) -> float` | Resolve the arbitration priority for one handler (lower first). | INTERNAL |
| `_run_handlers` | `async def _run_handlers(event_type: HookEventType, name: str, context: dict[str, Any]) -> list[HookResult]` |  | INTERNAL |
| `_dispatch_event` | `def _dispatch_event(event: HookStartedEvent \| HookResponseEvent) -> None` | Publish a hook lifecycle event onto the shared EventStream bus. | INTERNAL |

## Added APIs

- `set_runtime_context_provider(provider)` / `runtime_context()` — session
  context injected into external hook payloads.
- `emit_stop(response_text, tool_count, turn_count)` — dispatches Stop hooks
  (`on_turn_end`) and returns raw handler results; a following `emit_turn_end`
  for the same turn is skipped to prevent double dispatch.
