# `harness/encre/plugins/_transport_core.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 853 lines |
| Tag | — |
| `__all__` | — |
| Source | [_transport_core.py](../../../harness/encre/plugins/_transport_core.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolMetadata` | class | `class ToolMetadata` | Serialisable description of a tool (no execute reference). | PUBLIC |
| `CallResult` | class | `class CallResult` | Result of a remote tool execution. | PUBLIC |
| `PluginTransport` | class | `class PluginTransport` | Abstract transport for plugin execution. | PUBLIC |
| `LocalTransport` | class | `class LocalTransport` | In-process transport — the plugin runs in the host process. | PUBLIC |
| `PluginIsolationError` | class | `class PluginIsolationError` | Raised when a plugin worker cannot start with its required OS isolation. | PUBLIC |
| `PluginToolCancelled` | class | `class PluginToolCancelled` | Raised inside a transport RPC worker when the user cancelled the call. | PUBLIC |
| `set_local_plugin_policy` | function | `def set_local_plugin_policy(allow_untrusted_local: bool \| None=None) -> None` | Set host override for untrusted in-process execution (``None`` = env). | PUBLIC |
| `allow_untrusted_local_plugins` | function | `def allow_untrusted_local_plugins() -> bool` | True when the host policy explicitly allows untrusted local plugins. | PUBLIC |
| `is_trusted_manifest` | function | `def is_trusted_manifest(manifest: Any) -> bool` | True only for product-bundled or mandatory plugins (never by self-declared tier). | PUBLIC |
| `effective_allow_local` | function | `def effective_allow_local(manifest: Any, explicit_override: bool \| None=None) -> bool` | True when *manifest* may execute in the host process. | PUBLIC |
| `guard_policy_kwargs_for` | function | `def guard_policy_kwargs_for(manifest: Any, plugin_name: str='') -> dict[str, Any]` | Build ``guard.use_policy`` kwargs from manifest permissions/resources. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_LOCAL_POLICY_ENV`, `_LOCAL_POLICY_TRUE`, `_write_root_from_pattern`, `_is_async_callable`, `_has_running_loop`, `_await_on_current_loop`, `_skill_from_meta`, `_hook_from_meta`, `_LineReader`, `_NativeStdin`, `_grant_dirs`, `_plugin_read_paths`, `_plugin_write_paths`, `_ProcessTransportRpcMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.transport')` |
| `_LOCAL_POLICY_ENV` | `'ENCRE_ALLOW_LOCAL_PLUGINS'` |
| `_LOCAL_POLICY_TRUE` | `frozenset({'1', 'true', 'yes', 'on'})` |
| `_LOCAL_POLICY_OVERRIDE` | `None` |

## Classes

### `ToolMetadata`

Visibility: **PUBLIC** · Serialisable description of a tool (no execute reference).

| Field | Type | Default |
|---|---|---|
| `name` | `str` | ```` |
| `description` | `str` | ```` |
| `input_schema` | `dict[str, Any]` | ```` |
| `category` | `str` | `'general'` |
| `intents` | `list[str]` | `field(default_factory=lambda: ['general'])` |

### `CallResult`

Visibility: **PUBLIC** · Result of a remote tool execution.

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | ```` |
| `data` | `Any` | `None` |
| `error` | `str` | `''` |

### `PluginTransport`

Visibility: **PUBLIC** · Abstract transport for plugin execution.

| Field | Type | Default |
|---|---|---|
| `transport_name` | `str` | `'abstract'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `activate` | `def activate(context_snapshot: dict[str, Any] \| None=None) -> bool` |  | PUBLIC |
| `deactivate` | `def deactivate() -> None` |  | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `call_rpc` | `def call_rpc(method: str, params: dict[str, Any] \| None=None) -> Any` | Invoke a method on the plugin (used by skill/hook proxies). | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `aactivate` | `async def aactivate(context_snapshot: Any=None) -> Any` |  | PUBLIC |
| `adeactivate` | `async def adeactivate() -> Any` |  | PUBLIC |
| `aexecute_tool` | `async def aexecute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `health_check` | `def health_check() -> bool` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `LocalTransport` (PluginTransport)

Visibility: **PUBLIC** · In-process transport — the plugin runs in the host process.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin: Any) -> None` |  | INTERNAL |
| `_guard_policy_kwargs` | `def _guard_policy_kwargs() -> dict[str, Any]` | Build ``guard.use_policy`` arguments from this plugin's manifest. | INTERNAL |
| `_guard_scope` | `@contextlib.contextmanager def _guard_scope()` |  | INTERNAL |
| `aactivate` | `async def aactivate(context_snapshot: Any=None) -> bool` | Run ``on_activate`` on the current loop and thread inside guard scope. | PUBLIC |
| `activate` | `def activate(context_snapshot: Any=None) -> Any` | Sync entry: ``bool`` without a running loop, else coroutine for ``await``. | PUBLIC |
| `adeactivate` | `async def adeactivate() -> None` | Run ``on_deactivate`` on the current loop and thread inside guard scope. | PUBLIC |
| `deactivate` | `def deactivate() -> Any` | Sync entry: ``None`` without a running loop, else coroutine for ``await``. | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `_find_tool` | `def _find_tool(name: str) -> Any` |  | INTERNAL |
| `_finish_tool_call` | `def _finish_tool_call(name: str, args: dict[str, Any], t0: float, ok: bool, result_data: Any=None, error_text: str='') -> CallResult` |  | INTERNAL |
| `aexecute_tool` | `async def aexecute_tool(name: str, args: dict[str, Any]) -> CallResult` | Execute a tool on the current loop; async tools are awaited directly (cancellable), synchronous local tools run off-loop in guard scope. Process transport overrides this to kill the plugin worker on cancellation. | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> Any` | Sync entry: ``CallResult`` without a running loop, else coroutine for ``await``. | PUBLIC |
| `plugin` | `@property def plugin() -> Any` |  | PUBLIC |

### `_LineReader`

Visibility: **INTERNAL** · Line reader over a Rust ``SandboxSession`` byte pipe.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any, stream: str) -> None` |  | INTERNAL |
| `_drain` | `def _drain() -> bytes` |  | INTERNAL |
| `_pump` | `def _pump() -> None` |  | INTERNAL |
| `readline` | `def readline() -> str` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `_NativeStdin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any) -> None` |  | INTERNAL |
| `write` | `def write(data: str) -> int` |  | PUBLIC |
| `flush` | `def flush() -> None` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `PluginIsolationError` (RuntimeError)

Visibility: **PUBLIC** · Raised when a plugin worker cannot start with its required OS isolation.

### `_ProcessTransportRpcMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_resolve_limits` | `def _resolve_limits() -> tuple[int, int, float]` | Resolve manifest ``(memory_bytes, cpu_rate, cpu_fraction)`` limits via Rust (cached). | INTERNAL |
| `_config_snapshots` | `def _config_snapshots() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]` | Return `(plugin_config, config, fetch_domain_policy)` snapshots for the worker: the plugin's own `plugin_config/<name>/…` namespace, host keys it holds a `config_read` grant for, and the host fetch domain policy (always deployed). | INTERNAL |
| `_rpc` | `def _rpc(method: str, params: dict[str, Any] \| None=None, *, timeout_override: float \| None=None) -> Any` | Send a JSON-RPC request under lock; ``timeout_override`` bounds lifecycle RPCs. | INTERNAL |
| `set_fetch_domain_policy` | `def set_fetch_domain_policy(policy: Any) -> None` | Push a changed fetch domain policy into the running worker (`set_fetch_domain_policy` RPC). | PUBLIC |
| `activate` | `def activate(context_snapshot: dict[str, Any] \| None=None) -> bool` | Send `activate` with `plugin`, `resources`, `plugin_config`, `config` and `fetch_domain_policy` so the worker's `plugin_config_get` / `config_get` / SSRF guard match the host. | PUBLIC |
| `deactivate` | `def deactivate() -> None` |  | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `call_rpc` | `def call_rpc(method: str, params: dict[str, Any] \| None=None) -> Any` |  | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `health_check` | `def health_check() -> bool` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_local_plugin_policy` | `def set_local_plugin_policy(allow_untrusted_local: bool \| None=None) -> None` | Set host override for untrusted in-process execution (``None`` = env). | PUBLIC |
| `allow_untrusted_local_plugins` | `def allow_untrusted_local_plugins() -> bool` | True when the host policy explicitly allows untrusted local plugins. | PUBLIC |
| `is_trusted_manifest` | `def is_trusted_manifest(manifest: Any) -> bool` | True only for product-bundled or mandatory plugins (never by self-declared tier). | PUBLIC |
| `effective_allow_local` | `def effective_allow_local(manifest: Any, explicit_override: bool \| None=None) -> bool` | True when *manifest* may execute in the host process. | PUBLIC |
| `guard_policy_kwargs_for` | `def guard_policy_kwargs_for(manifest: Any, plugin_name: str='') -> dict[str, Any]` | Build ``guard.use_policy`` kwargs from manifest permissions/resources. | PUBLIC |

## Sandbox resource options

- `guard_policy_kwargs_for` applies `filter_resource_grants(plugin_name, manifest.resources)` on every policy build, so `LocalTransport` and worker callbacks honour live `plugin_configure` resource switches without restart.
- Trusted `tier="mandatory"` built-ins mirror the Rust engine's unrestricted grant: the returned guard policy carries the current host writable roots, wildcard network/listen and command access.
- `network:` / `net:` entries in `manifest.permissions` are admitted only while the plugin's `resource/network` switch is enabled; disabled network grants are dropped from both resource lists and permission-derived host patterns.
- List-form wildcards in declared resources are effective guard grants: `network: ["*"]` (or permission `network:*`) compiles to `network_patterns={"*":"allow"}` / `network_default="allow"`; `process_spawn: ["*"]` compiles to `allowed_commands=("*",)` and `guard._check_exec` allows any program for that wildcard. Live option filtering still removes the grant when the switch is off.
- Hook handlers are wrapped with `encre.sandbox.guard.wrap_scoped_callback` (shared with host-owned delegation callbacks); the local `_wrap_callback_in_scope` duplicate was removed.

## Core hardening (2026-12-27)

- `RemoteToolProxy` (now defined in `transport.py`) delegates tool execution to `transport.aexecute_tool` and raises `RuntimeError(result.error)` when `result.ok` is false; it never returns an un-awaited coroutine result.
