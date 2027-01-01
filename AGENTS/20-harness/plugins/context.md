# `harness/encre/plugins/context.py`

**Purpose** — The ``encre.*`` plugin API context.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 790 lines |
| Tag | — |
| `__all__` | — |
| Source | [context.py](../../../harness/encre/plugins/context.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PermissionError` | class | `class PermissionError` | Raised (and logged) when a plugin uses a surface it did not declare. | PUBLIC |
| `surface_permitted` | function | `def surface_permitted(manifest: Any, surface: str, *, allow_static: bool=False) -> bool` | Return True when *manifest* may contribute *surface*. Only `mandatory` is exempt; packed plugins need the surface token and engine policy, while pure declarative plugins may pass static manifest surfaces (skills/commands/templates/rules) via `allow_static=True`. | PUBLIC |
| `PluginContext` | class | `class PluginContext` | Per-plugin API surface handed to ``on_activate(context)``. | PUBLIC |
| `build_context` | function | `def build_context(plugin_name: str, host: dict[str, Any] \| None=None, undo_sink: Callable[[str, _UNDO], None] \| None=None, manifest: Any=None) -> PluginContext` | Build a :class:`PluginContext` from a host capability mapping. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_PERMISSION_EXEMPT_TIERS`, `_permission_granted`, `_make_api`, `_StateApi`, `_ResourceApi`

## Module constants

| Name | Value |
|---|---|
| `_UNDO` | `Callable[[], None]` |
| `_PERMISSION_EXEMPT_TIERS` | `frozenset({'mandatory'})` |
| `_STATIC_DECLARATIVE_SURFACES` | `frozenset({'skills', 'commands', 'templates', 'rules'})` |

`_PERMISSION_EXEMPT_TIERS` exempts only the `mandatory` tier (hardcoded runtime built-ins) from
**permission gating**; bundled `system-default` packages are gated exactly like user plugins
(they must declare e.g. `skills:register` / `tools:register` / `connectors:register`). Integrity
verification does not skip any tier. Pure declarative plugins have no code path to gate, so
their static manifest surfaces (`_STATIC_DECLARATIVE_SURFACES`) pass `allow_static=True`; the
engine's user-managed capability deny policy is still checked first.

`SURFACE_PERMISSIONS` maps runtime surfaces to tokens, including `tools → tools:register`,
`skills → skills:register`, `connectors → connectors:register`, `rules → rules:register`,
`gateway_adapters → connectors:register` (the IM connector runtime surface shares the
same unified connector token; there are no separate `mcp:register` / `gateways:register`
tokens).

## Classes

### `PermissionError` (Exception)

Visibility: **PUBLIC** · Raised (and logged) when a plugin uses a surface it did not declare.

### `PluginContext`

Visibility: **PUBLIC** · Per-plugin API surface handed to ``on_activate(context)``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin_name: str, *, undo_sink: Callable[[str, _UNDO], None] \| None=None, tool_registry: Any=None, backend_registry: Any=None, loop_bus: Any=None, event_bus: Any=None, permission_registry: Any=None, command_registry: Any=None, sub_agent_registry: Any=None, template_registry: Any=None, context_registry: Any=None, ui_registry: Any=None, contribution_registry: Any=None, gateway_registry: Any=None, memory_registry: Any=None, watch_provider_registry: Any=None, ws_handler_registry: Any=None, http_route_registry: Any=None, lifecycle_registry: Any=None, broadcast_host: Any=None, service_registry: Any=None, llm_host: Any=None, memory_host: Any=None, manifest: Any=None) -> None` |  | PUBLIC |
| `_gate` | `def _gate(surface: str) -> bool` | Return True when the plugin may use *surface*. | INTERNAL |
| `record_undo` | `def record_undo(undo: _UNDO) -> _UNDO` | Record *undo* on the plugin's rollback stack and return it. | PUBLIC |
| `drain_undos` | `def drain_undos() -> list[_UNDO]` | Return and clear locally-buffered undos (used when no sink). | PUBLIC |
| `broadcast` | attribute `_BroadcastApi` | Server-initiated push to every connected client (declares `ws:register`). | PUBLIC |
| `services` | attribute `_ServicesApi` | Replace core capability providers (declares `loop:intercept`). | PUBLIC |
| `watch_providers` | attribute `_WatchProvidersApi` | Register external-source watch providers consumed by the content-watch engine (declares `watch:register`). | PUBLIC |
| `logger` | attribute `logging.Logger` | Ambient logger named `encre.plugin.<plugin_name>`. | PUBLIC |
| `data_dir` | attribute `pathlib.Path` | Lazily resolved per-plugin private data directory (requires a host-local store). | PUBLIC |

### `_StateApi`

Visibility: **INTERNAL** · Per-plugin persistent JSON state (``encre.plugins.state``).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin_name: str) -> None` |  | PUBLIC |
| `get` | `def get(key: str, default: Any=None) -> Any` |  | PUBLIC |
| `set` | `def set(key: str, value: Any) -> None` |  | PUBLIC |
| `delete` | `def delete(key: str) -> None` |  | PUBLIC |
| `clear` | `def clear() -> None` |  | PUBLIC |
| `keys` | `def keys() -> list[str]` |  | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` |  | PUBLIC |

### `_ResourceApi`

Visibility: **INTERNAL** · Controlled network / filesystem / system-info access for one plugin.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin_name: str, llm_host: Any=None, memory_host: Any=None) -> None` | `memory_host` is the injected host user-memory implementation. | PUBLIC |
| `_memory` | `def _memory() -> Any` | Resolve the injected memory host, else the persona provider (lazily). | INTERNAL |
| `_check` | `def _check(kind: str, target: str) -> None` |  | INTERNAL |
| `_device_allowed` | `def _device_allowed(category: str) -> None` | Refuse a hardware-facing resource when the app-wide permission is off. | INTERNAL |
| `fetch` | `async def fetch(url: str, *, method: str='GET', headers: dict[str, str] \| None=None, json: Any=None, timeout: float=15.0) -> dict[str, Any]` | Engine-gated HTTP request; returns ``{"status", "headers", "text"}``. | PUBLIC |
| `read_text` | `def read_text(path: str, *, encoding: str='utf-8') -> str` | Engine-gated file read; the path must match a ``file_read`` glob. | PUBLIC |
| `write_text` | `def write_text(path: str, text: str, *, encoding: str='utf-8') -> None` | Engine-gated file write; the path must match a ``file_write`` glob. | PUBLIC |
| `info` | `def info(key: str) -> str` | Engine-gated basic system info for a whitelisted *key*; also requires the `system` device permission. | PUBLIC |
| `check` | `def check(kind: str, target: str) -> bool` | Ask the engine directly whether *kind* access to *target* is granted. | PUBLIC |
| `env` | `def env(name: str) -> str` | Engine-gated environment variable read. | PUBLIC |
| `spawn` | `def spawn(program: str, *args: str, timeout: float=30.0) -> dict[str, Any]` | Engine-gated subprocess execution against the program whitelist. | PUBLIC |
| `listen` | `async def listen(host: str, port: int, handler: Any) -> Any` | Engine-gated TCP listener against the ``network_listen`` grants. | PUBLIC |
| `clipboard_read` | `def clipboard_read() -> str` | Engine-gated clipboard read (requires ``clipboard: read\|both``); also requires the `input` device permission. | PUBLIC |
| `clipboard_write` | `def clipboard_write(text: str) -> None` | Engine-gated clipboard write (requires ``clipboard: write\|both``); also requires the `input` device permission. | PUBLIC |
| `screenshot` | `def screenshot(monitor: int=0) -> bytes` | Engine-gated screen capture (requires ``screen = true``); also requires the `display` device permission. | PUBLIC |
| `memory_read` | `def memory_read(section: str='user') -> str` | Engine-gated host user-memory read (`memory_read = true`) via the injected memory host. | PUBLIC |
| `memory_write` | `def memory_write(section: str, content: str) -> None` | Engine-gated host user-memory write (`memory_write = true`) via the injected memory host. | PUBLIC |
| `session_history` | `def session_history() -> list[dict[str, Any]]` | Engine-gated host session metadata read (``session_read = true``). | PUBLIC |
| `config_get` | `def config_get(key: str) -> Any` | Engine-gated host configuration read (``config_read`` key glob). | PUBLIC |
| `config_set` | `def config_set(key: str, value: Any) -> None` | Engine-gated host configuration write (``config_write = true``). | PUBLIC |
| `device_permission_allowed` | `def device_permission_allowed(category: str) -> bool` | App-wide device permission check for plugins with their own collectors. | PUBLIC |
| `device_permission_snapshot` | `def device_permission_snapshot() -> dict[str, Any]` | Effective master switch and per-category map. | PUBLIC |
| `plugin_config_get` | `def plugin_config_get(key: str) -> Any` | Read a value from this plugin's own config namespace. | PUBLIC |
| `plugin_config_set` | `def plugin_config_set(key: str, value: Any) -> None` | Write a value into this plugin's own config namespace through `config_store.set_plugin_config`. | PUBLIC |
| `llm_chat` | `async def llm_chat(messages: list[dict[str, Any]], *, max_tokens: int \| None=None, system: str \| None=None) -> str` | Engine-gated LLM call through the host backend (``llm_call = true``). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_context` | `def build_context(plugin_name: str, host: dict[str, Any] \| None=None, undo_sink: Callable[[str, _UNDO], None] \| None=None, manifest: Any=None) -> PluginContext` | Build a :class:`PluginContext` from a host capability mapping. | PUBLIC |
| `surface_permitted` | `def surface_permitted(manifest: Any, surface: str) -> bool` | Return True when *manifest* may contribute *surface* (tier exemption + `_permission_granted`). | PUBLIC |

<!-- sandbox-cli-grants -->
## Surface option gate

- `surface_permitted(...)` also requires `option_enabled(plugin, "surface", required)`; disabling a surface row in plugin settings makes that surface token fail even when declared in `permissions`.
