# `harness/encre/plugins/_context_api.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 512 lines |
| Tag | — |
| `__all__` | — |
| Source | [_context_api.py](../../../harness/encre/plugins/_context_api.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_UNDO`, `_noop_undo`, `_ApiBase`, `_ToolsApi`, `_BackendsApi`, `_LoopApi`, `_EventsApi`, `_PermissionsApi`, `_CommandsApi`, `_SubAgentsApi`, `_TemplatesApi`, `_ContextProvidersApi`, `_UIProvidersApi`, `_UIContributionsApi`, `_GatewayAdaptersApi`, `_MemoryStoresApi`, `_WatchProvidersApi`, `_WSHandlersApi`, `_adapt_ws_handler`, `_HTTPRoutesApi`, `_LifecycleApi`, `_BroadcastApi`, `_ServicesApi`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins')` |
| `_UNDO` | `Callable[[], None]` |

## Classes

### `_ApiBase`

Visibility: **INTERNAL** · Shared no-host guard for context APIs.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(host: Any, plugin_name: str) -> None` |  | INTERNAL |
| `_absent` | `def _absent() -> _UNDO` |  | INTERNAL |

### `_ToolsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.tools`` — register tools into the live tool registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(tool: Any) -> _UNDO` | Register *tool*; returns its undo closure. | PUBLIC |

### `_BackendsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.backends`` — register model backend classes.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(name: str, backend_class: type) -> _UNDO` | Register backend class under *name*; returns undo. | PUBLIC |

### `_LoopApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.loop`` — intercept loop phases via the event backbone.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `intercept` | `def intercept(phase: str, handler: Callable[..., Any], *, priority: int=100, timeout: float=5.0) -> _UNDO` | Register *handler* as a phase hook on the backbone; returns undo. | PUBLIC |

### `_EventsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.events`` — typed plugin event pub/sub (always permitted).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `subscribe` | `def subscribe(event_type: str, handler: Callable[..., Any]) -> _UNDO` | Subscribe to *event_type*; returns the unsubscribe closure. | PUBLIC |
| `emit` | `def emit(event_type: str, payload: dict[str, Any] \| None=None) -> None` | Emit a plugin event (best effort; never raises into the plugin). | PUBLIC |

### `_PermissionsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.permissions`` — register permission policies.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(policy: Any) -> _UNDO` | Register *policy*; returns undo. | PUBLIC |

### `_CommandsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre_agent.commands`` — register slash commands.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(command: dict[str, Any]) -> _UNDO` | Register a slash-command definition; returns undo. | PUBLIC |

### `_SubAgentsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.sub_agents`` — register sub-agent definitions.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(definition: dict[str, Any]) -> _UNDO` | Register a sub-agent definition; returns undo. | PUBLIC |

### `_TemplatesApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.templates`` -- register prompt templates.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(name: str, template: str) -> _UNDO` | Register prompt template under *name*; returns undo. | PUBLIC |
| `render` | `def render(name: str, **variables: Any) -> str` | Render a registered template with ``{var}`` substitution. | PUBLIC |

### `_ContextProvidersApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.context_providers`` -- inject context messages (S6).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(provider: Any) -> _UNDO` | Register a context *provider*; returns undo. | PUBLIC |

### `_UIProvidersApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.ui_providers`` -- inject desktop UI components (S7).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(provider: Any) -> _UNDO` | Register a UI *provider*; returns undo. | PUBLIC |

### `_UIContributionsApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.ui_contributions`` -- declarative UI contributions.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(kind: str, spec: Any) -> _UNDO` | Register a *contribution* of *kind*; returns undo. | PUBLIC |

### `_GatewayAdaptersApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.gateway_adapters`` -- register IM platform adapters (S8).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(adapter: Any) -> _UNDO` | Register a gateway *adapter*; returns undo. | PUBLIC |

### `_MemoryStoresApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.memory_stores`` -- register memory storage backends (S9).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(store: Any) -> _UNDO` | Register a memory *store*; returns undo. | PUBLIC |

### `_WatchProvidersApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.watch_providers`` -- register external-source watch providers for the content-watch engine.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(provider: Any) -> _UNDO` | Register a watch *provider*; returns undo (removes it on plugin deactivation). | PUBLIC |

### `_WSHandlersApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.ws_handlers`` -- register custom WS message handlers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(message_type: str, handler: Any) -> _UNDO` | Register a WS handler for *message_type*; returns undo. | PUBLIC |

### `_HTTPRoutesApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.http_routes`` -- register custom HTTP admin routes.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(method: str, path: str, handler: Any) -> _UNDO` | Register an HTTP route; returns undo. | PUBLIC |

### `_LifecycleApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.lifecycle`` -- register server lifecycle hooks.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(event: str, handler: Any) -> _UNDO` | Register a lifecycle *handler* for *event*; returns undo. | PUBLIC |

### `_BroadcastApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.broadcast`` -- push a server-initiated frame to every client.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `send` | `async def send(event_type: str, payload: dict[str, Any] \| None=None) -> None` | Broadcast ``event_type`` with ``payload`` to all connected clients. | PUBLIC |

### `_ServicesApi` (_ApiBase)

Visibility: **INTERNAL** · ``encre.services`` -- replace core capability providers on this loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(name: str, provider: Any) -> _UNDO` | Replace the provider served by seam ``name``; returns undo. | PUBLIC |
| `resolve` | `def resolve(name: str) -> Any` | Return the provider currently serving ``name`` (``None`` if absent). | PUBLIC |
| `names` | `def names() -> list[str]` | Return every registered seam name on this loop. | PUBLIC |

