# `core/encre_agent/gateway/run.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 1294 lines |
| Tag | — |
| `__all__` | — |
| Source | [run.py](../../../core/encre_agent/gateway/run.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GatewayRunner` | class | `class GatewayRunner` | Owns and drives every IM platform adapter for the lifetime of the gateway. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_extract_adapter_config`, `_export_adapter_env`

## Classes

### `GatewayRunner`

Visibility: **PUBLIC** · Owns and drives every IM platform adapter for the lifetime of the gateway.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_manager=None, config=None, status_callback: Callable[[dict[str, Any]], None] \| None=None, plugin_host: Any=None) -> None` | Wire the runner's collaborators and pre-load persisted routing state. | PUBLIC |
| `router` | `@property def router()` | Return the event router used to reach the agent core. | PUBLIC |
| `session_store` | `@property def session_store() -> SessionStore` | Return the shared session routing store. | PUBLIC |
| `get_adapter` | `def get_adapter(name: str) -> BasePlatformAdapter \| None` | Return a connected adapter instance by registry name. | PUBLIC |
| `delivery` | `@property def delivery() -> DeliveryRouter` | Return the outbound delivery router, constructing it on first use. | PUBLIC |
| `instances` | `@property def instances() -> dict[str, BasePlatformAdapter]` | Return the live adapter registry. | PUBLIC |
| `sync_plugin_adapters` | `def sync_plugin_adapters() -> None` | Bridge plugin-registered adapter specs into the platform registry, skipping names whose spec object is unchanged (cached in `_plugin_adapter_objects`) and removing vanished specs. | PUBLIC |
| `_spawn_plugin_stop` | `def _spawn_plugin_stop(name: str) -> None` | Asynchronously stop one plugin adapter, best-effort. | INTERNAL |
| `_spawn_plugin_start` | `def _spawn_plugin_start(name: str) -> None` | Auto-start a newly bridged plugin adapter when a stored config | INTERNAL |
| `stop_plugin_adapters` | `async def stop_plugin_adapters(plugin_name: str) -> None` | Stop and unregister every live adapter contributed by *plugin_name*; also drops its cached spec objects. | PUBLIC |
| `start` | `async def start() -> None` | Bring the gateway up: load config, discover adapters, load hooks. | PUBLIC |
| `stop` | `async def stop() -> None` | Tear down every adapter, the WS bridge, and the session store. | PUBLIC |
| `start_ws_bridge` | `async def start_ws_bridge(host: str='127.0.0.1', port: int=18792) -> None` | Serve remote/plugin adapters on a local WebSocket endpoint. | PUBLIC |
| `start_adapter` | `async def start_adapter(name: str, config: dict[str, Any]) -> bool` | Instantiate, validate, and connect one adapter by registry name. | PUBLIC |
| `stop_adapter` | `async def stop_adapter(name: str) -> None` | Disconnect and unregister one adapter. | PUBLIC |
| `stop_all` | `async def stop_all() -> None` | Stop every registered adapter, one disconnect per adapter. | PUBLIC |
| `apply_config` | `async def apply_config(flat_config: dict[str, Any]) -> None` | Reconcile a flat config push from the frontend with live adapters. | PUBLIC |
| `_resolve_adapter_target_models` | `def _resolve_adapter_target_models(adapter_id: str) -> list[str] \| None` | Return the model restriction configured for one adapter. | INTERNAL |
| `get_status` | `def get_status() -> dict[str, Any]` | Build the aggregated adapter status consumed by the desktop UI. | PUBLIC |
| `_handle_message` | `async def _handle_message(adapter: BasePlatformAdapter, event: MessageEvent) -> None` | Entry point for inbound platform messages, wired as the adapter callback. | INTERNAL |
| `_handle_message_with_agent` | `async def _handle_message_with_agent(adapter: BasePlatformAdapter, source: SessionSource, event: MessageEvent, session_key: str) -> None` | Run the agent for one inbound message and deliver the answer. | INTERNAL |
| `_handle_adapter_fatal_error` | `async def _handle_adapter_fatal_error(adapter: BasePlatformAdapter) -> None` | Handle an adapter-reported fatal transport error. | INTERNAL |
| `resolve_session` | `async def resolve_session(adapter_name: str, source: SessionSource) -> str` | Resolve or create a session id for one platform source. | PUBLIC |
| `_notify_status` | `async def _notify_status() -> None` | Push the current status snapshot to the frontend. | INTERNAL |

## Notes

- `_resolve_adapter_target_models` returns `None` for an off/unconfigured
  pool, a non-empty id list for a restricted pool, or `[]` for an enabled
  empty pool. `_handle_message_with_agent` refuses a message with a visible
  notice when the resolved pool is `[]`, before applying any `/model` pin.
- Before submitting a turn, `_handle_message_with_agent` stages
  `event.media_urls` / `event.media_types` into the session's `files/tmp`
  directory via `encre_agent.attachments.stage_inbound_media` and passes the
  resulting attachment dicts to `EventRouter.submit_stream(attachments=...)`,
  so IM images/documents use the same attachment pipeline as the desktop
  composer.

