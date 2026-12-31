# `harness/encre/plugins/transport.py`

**Purpose** — Distributed plugin transport layer.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 756 lines |
| Tag | — |
| `__all__` | — |
| Source | [transport.py](../../../harness/encre/plugins/transport.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolMetadata` | class | `class ToolMetadata` | Serialisable description of a tool (no execute reference). | PUBLIC |
| `CallResult` | class | `class CallResult` | Result of a remote tool execution. | PUBLIC |
| `PluginTransport` | class | `class PluginTransport` | Abstract transport for plugin execution. | PUBLIC |
| `LocalTransport` | class | `class LocalTransport` | In-process transport — the plugin runs in the host process. | PUBLIC |
| `ProcessTransport` | class | `class ProcessTransport` | Subprocess sandbox transport — plugin runs in a child process. | PUBLIC |
| `RemoteTransport` | class | `class RemoteTransport` | Network plugin transport — tools executed at a remote HTTP endpoint. | PUBLIC |
| `RemoteToolProxy` | class | `class RemoteToolProxy` | Transparent proxy wrapping a remote/process tool. | PUBLIC |
| `create_transport` | function | `def create_transport(manifest: Any, plugin: Any=None, pkg_dir: Path \| None=None, mode: str \| None=None) -> PluginTransport` | Select and instantiate the appropriate transport for a plugin. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_WORKER_SCRIPT`, `_WATCHDOG_INTERVAL`, `_CPU_GRACE_S`, `_CPU_OVER_LIMIT_POLLS`, `_IS_WINDOWS`, `_prepare_env`, `_NativeSandboxProcess`, `_spawn_native_worker`

## Module constants

| Name | Value |
|---|---|
| `_WORKER_SCRIPT` | `Path(__file__).parent / '_worker.py'` |
| `_WATCHDOG_INTERVAL` | `0.5` |
| `_CPU_GRACE_S` | `10.0` |
| `_CPU_OVER_LIMIT_POLLS` | `3` |
| `_IS_WINDOWS` | `sys.platform == 'win32'` |

## Classes

### `ToolMetadata`

Visibility: **PUBLIC** · Serialisable description of a tool (no execute reference).

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `` |
| `input_schema` | `dict[str, Any]` | `` |
| `category` | `str` | `'general'` |
| `intents` | `list[str]` | `field(default_factory=lambda: ['general'])` |

### `CallResult`

Visibility: **PUBLIC** · Result of a remote tool execution.

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | `` |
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
| `health_check` | `def health_check() -> bool` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `LocalTransport` (PluginTransport)

Visibility: **PUBLIC** · In-process transport — the plugin runs in the host process.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin: Any) -> None` |  | PUBLIC |
| `activate` | `def activate(context_snapshot: dict[str, Any] \| None=None) -> bool` | In-process plugins receive the live context via on_activate. | PUBLIC |
| `deactivate` | `def deactivate() -> None` |  | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `plugin` | `@property def plugin() -> Any` |  | PUBLIC |

### `_NativeSandboxProcess`

Visibility: **INTERNAL** · Popen-compatible handle over a Rust ``SandboxSession``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any, isolation: str) -> None` |  | PUBLIC |
| `pid` | `@property def pid() -> int` |  | PUBLIC |
| `stdout` | `@property def stdout() -> _LineReader` |  | PUBLIC |
| `stderr` | `@property def stderr() -> _LineReader` |  | PUBLIC |
| `poll` | `def poll() -> int \| None` |  | PUBLIC |
| `wait` | `def wait(timeout: float \| None=None) -> int` |  | PUBLIC |
| `terminate` | `def terminate() -> None` |  | PUBLIC |
| `kill` | `def kill() -> None` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `ProcessTransport` (PluginTransport)

Visibility: **PUBLIC** · Subprocess sandbox transport — plugin runs in a child process.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(factory_target: str, pkg_dir: Path, resource_limits: dict[str, Any] \| None=None, resource_grants: dict[str, Any] \| None=None, plugin_name: str='', require_isolation: bool=True, allow_unisolated: bool=False, native_spawn_timeout: float=120.0, module_file: str='') -> None` |  | PUBLIC |
| `_next_id` | `def _next_id() -> int` |  | INTERNAL |
| `_kill_process_tree` | `def _kill_process_tree() -> None` | Terminate the whole child tree on every platform. | INTERNAL |
| `_ensure_process` | `def _ensure_process() -> bool` |  | INTERNAL |
| `_rpc_locked` | `def _rpc_locked(method: str, params: dict[str, Any] \| None=None, timeout_override: float \| None=None) -> Any` | RPC implementation; caller must hold :attr:`_rpc_lock`. | INTERNAL |
| `_watchdog_loop` | `def _watchdog_loop() -> None` | S1: monitor subprocess memory/CPU and kill on limit exceed. | INTERNAL |
| `_kill_process` | `def _kill_process(reason: str='') -> None` | Force-kill the subprocess and mark it as watchdog-killed. | INTERNAL |
| `_stop_watchdog` | `def _stop_watchdog() -> None` | Signal the watchdog thread to stop and wait for it. | INTERNAL |
| `activate` | `def activate(context_snapshot: dict[str, Any] \| None=None) -> bool` |  | PUBLIC |
| `deactivate` | `def deactivate() -> None` |  | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `call_rpc` | `def call_rpc(method: str, params: dict[str, Any] \| None=None) -> Any` |  | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `health_check` | `def health_check() -> bool` |  | PUBLIC |
| `close` | `def close() -> None` |  | PUBLIC |

### `RemoteTransport` (PluginTransport)

Visibility: **PUBLIC** · Network plugin transport — tools executed at a remote HTTP endpoint.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(endpoint: str, plugin_name: str='', auth_token: str='', timeout_s: float=30.0) -> None` |  | PUBLIC |
| `_headers` | `def _headers() -> dict[str, str]` |  | INTERNAL |
| `_post` | `def _post(method: str, params: dict[str, Any] \| None=None) -> Any` |  | INTERNAL |
| `activate` | `def activate(context_snapshot: dict[str, Any] \| None=None) -> bool` |  | PUBLIC |
| `deactivate` | `def deactivate() -> None` |  | PUBLIC |
| `get_tool_metas` | `def get_tool_metas() -> list[ToolMetadata]` |  | PUBLIC |
| `get_skill_metas` | `def get_skill_metas() -> list[dict[str, Any]]` |  | PUBLIC |
| `get_hook_metas` | `def get_hook_metas() -> list[tuple[str, dict[str, Any]]]` |  | PUBLIC |
| `call_rpc` | `def call_rpc(method: str, params: dict[str, Any] \| None=None) -> Any` |  | PUBLIC |
| `execute_tool` | `def execute_tool(name: str, args: dict[str, Any]) -> CallResult` |  | PUBLIC |
| `health_check` | `def health_check() -> bool` |  | PUBLIC |

### `RemoteToolProxy`

Visibility: **PUBLIC** · Transparent proxy wrapping a remote/process tool.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(endpoint: str, plugin_name: str='', auth_token: str='', timeout_s: float=30.0) -> None` |  | PUBLIC |
| `execute` | `def execute(**kwargs: Any) -> Any` |  | PUBLIC |
| `aexecute` | `async def aexecute(**kwargs: Any) -> Any` |  | PUBLIC |
| `to_openai_format` | `def to_openai_format() -> dict[str, Any]` |  | PUBLIC |
| `to_anthropic_format` | `def to_anthropic_format() -> dict[str, Any]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_transport` | `def create_transport(manifest: Any, plugin: Any=None, pkg_dir: Path \| None=None, mode: str \| None=None) -> PluginTransport` | Select and instantiate the appropriate transport for a plugin. | PUBLIC |

## Worker environment

Variables `ProcessTransport._ensure_process` exports to the child (`harness/encre/plugins/_worker.py` consumes them):

| Variable | Meaning |
|---|---|
| `ENCRE_PLUGIN_FACTORY` | Dotted `module:factory` target the worker imports. |
| `ENCRE_PLUGIN_STATE_PATH` | The plugin's own state file. |
| `ENCRE_PLUGIN_NAME` | Plugin name whose grants the worker's audit hook arbitrates. |
| `ENCRE_PLUGIN_RESOURCES` | JSON of the manifest grants, deployed with `_native.permission_set_plugin_resources` before any plugin code is imported. |
| `ENCRE_PLUGIN_MEMORY_BYTES` | Address-space ceiling applied as `RLIMIT_AS` (POSIX only). |
| `PYTHONPATH` | Prepended with `pkg_dir` so the package is importable. |

## 2026-12-27 untrusted unisolated-fallback host gate

`create_transport(manifest, ...)` passes `allow_unisolated=True` to `ProcessTransport` only when the manifest is trusted (source `bundled`/`mandatory`) or the host sets `ENCRE_ALLOW_UNISOLATED_PLUGINS=1`. Untrusted user packages declaring `[tool.ea] allow_unisolated=true` therefore cannot self-authorize a bare-Popen fallback; direct `ProcessTransport(..., require_isolation=False, allow_unisolated=True)` construction retains its explicit opt-in contract for host code and legacy tests. Regression: `test_create_transport_gates_untrusted_unisolated_fallback`.

<!-- sandbox-cli-grants -->
## Resource option filtering and confined worker spawn

- `create_transport` derives grants from `manifest_with_resource_options(manifest)` (`encre.plugins.options`), the same canonical filtered manifest activation pushes to the engine; disabling a resource switch changes what the worker sees.
- `ProcessTransport._ensure_process` passes the `environment` grant whitelist to `_prepare_env(extra, allow)` and resolves Rust limits into `limits_json` (`memory_bytes`, `cpu_rate`) for `_spawn_native_worker`.
- `_spawn_native_worker(..., grants, limits_json)` calls the single native entry `SandboxSession.spawn_confined(argv, cwd, env, None, read_paths, write_paths, grants_json, limits_json)`, so worker OS confinement applies the same network/file/process/env grants as CLI runs.
