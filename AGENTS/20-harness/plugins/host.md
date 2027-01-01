# `harness/encre/plugins/host.py`

**Purpose** — Plugin host capability object.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 979 lines |
| Tag | — |
| `__all__` | — |
| Source | [host.py](../../../harness/encre/plugins/host.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginHost` | class | `class PluginHost` | Concrete host capability provider for :class:`PluginContext`. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_UNDO`, `_MAX_PLUGIN_CONTEXT_MESSAGES`, `_noop_undo`, `_invoke_maybe_coro`

## Module constants

| Name | Value |
|---|---|
| `_UNDO` | `Callable[[], None]` |
| `_MAX_PLUGIN_CONTEXT_MESSAGES` | `50` |

## Classes

### `PluginHost`

Visibility: **PUBLIC** · Concrete host capability provider for :class:`PluginContext`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(*, tool_registry: Any=None, hook_system: Any=None, backend_registry: Any=None, permission_registry: Any=None, memory: Any=None, service_registry: Any=None) -> None` | `memory` is the host user-memory implementation (product-injected); `service_registry` is the loop's capability-seam registry backing `context.services`. | PUBLIC |
| `build_host_dict` | `def build_host_dict() -> dict[str, Any]` | Return the surface→host mapping for :meth:`build_context` (`memory` is the injected implementation; `broadcast` and `watch_providers` expose the host itself; `services` exposes the loop's `ServiceRegistry`; `_ResourceApi` resolves `memory` lazily when absent). | PUBLIC |
| `plugin_register_tool` | `def plugin_register_tool(tool: Any, source: str='') -> _UNDO` | Register *tool*; returns undo closure. | PUBLIC |
| `register_tool` | `def register_tool(tool: Any) -> _UNDO` | Legacy fallback for old-style registries. | PUBLIC |
| `_remove_tool` | `def _remove_tool(tool: Any) -> None` |  | INTERNAL |
| `plugin_register_backend` | `def plugin_register_backend(name: str, backend_class: type, source: str='') -> _UNDO` | Register backend class under *name*; returns undo. | PUBLIC |
| `on` | `def on(phase: str, handler: Callable[..., Any], *, source: str='', priority: int=100, timeout: float=5.0) -> None` | Register *handler* as a phase hook with admission metadata. | PUBLIC |
| `replay_phase_handlers_into` | `def replay_phase_handlers_into(hook_system: Any) -> int` | Replay staged phase handlers into a *real* hook system. | PUBLIC |
| `collect_context_messages` | `async def collect_context_messages(context_state: dict[str, Any] \| None=None, *, timeout: float=5.0) -> list[dict[str, Any]]` | Collect context messages from every registered plugin provider. | PUBLIC |
| `collect_memory_fragments` | `async def collect_memory_fragments(query: str, *, top_k: int=3, timeout: float=5.0) -> list[Any]` | Collect recall fragments from registered plugin memory stores. | PUBLIC |
| `collect_permission_votes` | `async def collect_permission_votes(tool_name: str, *, timeout: float=3.0) -> list[bool]` | Return the plugin-policy verdict for *tool_name* from the engine. | PUBLIC |
| `off` | `def off(phase: str, handler: Callable[..., Any]) -> None` | Remove *handler* from *phase*. | PUBLIC |
| `subscribe` | `def subscribe(event_type: str, handler: Callable[..., Any], source: str='') -> _UNDO` | Subscribe to *event_type*; returns unsubscribe closure. | PUBLIC |
| `emit` | `def emit(event_type: str, payload: dict[str, Any] \| None=None, source: str='') -> None` | Emit a plugin event (best effort, per-subscriber isolated copy). | PUBLIC |
| `_unsubscribe` | `def _unsubscribe(event_type: str, source: str, handler: Callable[..., Any]) -> None` |  | INTERNAL |
| `plugin_register_policy` | `def plugin_register_policy(policy: Any, source: str='') -> _UNDO` | Register declarative permission rules; returns undo. | PUBLIC |
| `_remove_plugin_policies` | `def _remove_plugin_policies(source: str) -> None` |  | INTERNAL |
| `plugin_register_command` | `def plugin_register_command(command: dict[str, Any], source: str='') -> _UNDO` | Register a slash-command definition; first owner wins. | PUBLIC |
| `plugin_register_sub_agent` | `def plugin_register_sub_agent(definition: dict[str, Any], source: str='') -> _UNDO` | Register a sub-agent definition; first owner wins. | PUBLIC |
| `plugin_register_template` | `def plugin_register_template(name: str, template: str, source: str='') -> _UNDO` | Register prompt template under *name*; first owner wins. | PUBLIC |
| `plugin_register_context_provider` | `def plugin_register_context_provider(provider: Any, source: str='') -> _UNDO` | Register a context *provider*; returns undo. | PUBLIC |
| `plugin_register_system_prompt` | `def plugin_register_system_prompt(section: Any, source: str='') -> _UNDO` | Register a system-prompt *section* contribution; returns undo. | PUBLIC |
| `collect_system_prompt_sections` | `def collect_system_prompt_sections() -> list[str]` | Collect plugin system-prompt section texts, priority-sorted. | PUBLIC |
| `plugin_register_ui_provider` | `def plugin_register_ui_provider(provider: Any, source: str='') -> _UNDO` | Register a UI *provider*; returns undo. | PUBLIC |
| `plugin_register_contribution` | `def plugin_register_contribution(kind: str, spec: Any, source: str='') -> _UNDO` | Register a declarative UI *contribution*; returns undo. | PUBLIC |
| `plugin_register_gateway_adapter` | `def plugin_register_gateway_adapter(adapter: Any, source: str='') -> _UNDO` | Register a gateway *adapter*; returns undo. | PUBLIC |
| `plugin_register_memory_store` | `def plugin_register_memory_store(store: Any, source: str='') -> _UNDO` | Register a memory *store*; returns undo. | PUBLIC |
| `plugin_register_watch_provider` | `def plugin_register_watch_provider(provider: Any, source: str='') -> _UNDO` | Register a watch *provider* in the shared watch registry; returns undo. | PUBLIC |
| `plugin_register_ws_handler` | `def plugin_register_ws_handler(message_type: str, handler: Callable[..., Any], source: str='') -> _UNDO` | Register a WS message handler for *message_type*; returns undo. | PUBLIC |
| `plugin_register_http_route` | `def plugin_register_http_route(method: str, path: str, handler: Callable[..., Any], source: str='') -> _UNDO` | Register an HTTP admin route; returns undo. | PUBLIC |
| `plugin_register_lifecycle_hook` | `def plugin_register_lifecycle_hook(event: str, handler: Callable[..., Any], source: str='') -> _UNDO` | Register a lifecycle *handler* for *event* (startup/shutdown). | PUBLIC |
| `fire_lifecycle` | `async def fire_lifecycle(event: str, *args: Any, **kwargs: Any) -> None` | Fire lifecycle *event* hooks (async, best-effort). | PUBLIC |
| `can_broadcast` | `@property def can_broadcast() -> bool` | True when a transport broadcaster is attached to this host. | PUBLIC |
| `broadcast` | `async def broadcast(event_type: str, payload: dict[str, Any]) -> None` | Broadcast a WS event to all connected frontend clients. | PUBLIC |
| `tools` | `@property def tools() -> list[Any]` |  | PUBLIC |
| `backends` | `@property def backends() -> dict[str, type]` |  | PUBLIC |
| `policies` | `@property def policies() -> dict[str, dict[str, str]]` | Declarative plugin permission rules live in the Rust engine. | PUBLIC |
| `commands` | `@property def commands() -> dict[str, dict[str, Any]]` |  | PUBLIC |
| `sub_agents` | `@property def sub_agents() -> dict[str, dict[str, Any]]` |  | PUBLIC |
| `templates` | `@property def templates() -> dict[str, str]` |  | PUBLIC |
| `context_providers` | `@property def context_providers() -> list[Any]` |  | PUBLIC |
| `ui_providers` | `@property def ui_providers() -> list[Any]` |  | PUBLIC |
| `ui_provider_entries` | `@property def ui_provider_entries() -> list[dict[str, Any]]` | Raw ``{provider, source}`` entries (source = plugin name). | PUBLIC |
| `contribution_entries` | `@property def contribution_entries() -> list[dict[str, Any]]` | Declarative UI contributions as ``{kind, spec, source}`` entries. | PUBLIC |
| `command_entries` | `@property def command_entries() -> list[dict[str, Any]]` | Plugin-registered slash-command definitions (``plugin`` = source). | PUBLIC |
| `tool_meta_entries` | `@property def tool_meta_entries() -> list[dict[str, Any]]` | Merged tool UI metadata entries (``{name, meta, source}``). | PUBLIC |
| `set_tool_meta_entries` | `def set_tool_meta_entries(entries: Any) -> None` | Replace the tool UI metadata entries. | PUBLIC |
| `gateway_adapters` | `@property def gateway_adapters() -> list[Any]` |  | PUBLIC |
| `memory_stores` | `@property def memory_stores() -> list[Any]` |  | PUBLIC |
| `ws_handlers` | `@property def ws_handlers() -> dict[str, Callable[..., Any]]` |  | PUBLIC |
| `ws_handlers_for` | `def ws_handlers_for(plugin: str) -> dict[str, Callable[..., Any]]` | Snapshot of one plugin's WS handlers (empty for unknown plugins). | PUBLIC |
| `get_ws_handler` | `def get_ws_handler(message_type: str, plugin: str='') -> Callable[..., Any] \| None` | Return the handler for ``(plugin, message_type)``. | PUBLIC |
| `http_routes` | `@property def http_routes() -> list[dict[str, Any]]` |  | PUBLIC |
| `lifecycle_hooks` | `@property def lifecycle_hooks() -> dict[str, list[Callable[..., Any]]]` |  | PUBLIC |
| `_remove_item` | `@staticmethod def _remove_item(lst: list[Any], item: Any) -> None` |  | INTERNAL |

