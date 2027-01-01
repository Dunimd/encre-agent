# `harness/encre/plugins/discovery_cache.py`

**Purpose** — Persisted EA discovery snapshot with lazy plugin shells.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 741 lines |
| Tag | — |
| `__all__` | — |
| Source | [discovery_cache.py](../../../harness/encre/plugins/discovery_cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `package_stamp` | function | `def package_stamp(pkg: Any) -> str` | Cheap change stamp for one EA package directory (includes the `encre-plugin.sig` sidecar so re-signing invalidates the snapshot). | PUBLIC |
| `cache_path` | function | `def cache_path(root: Path) -> Path` |  | PUBLIC |
| `load_cache` | function | `def load_cache(root: Path) -> dict[str, dict[str, Any]]` | Return the in-memory snapshot for *root*, loading it on first use. | PUBLIC |
| `save_cache` | function | `def save_cache(root: Path, entries: dict[str, dict[str, Any]]) -> None` | Persist *entries* atomically (best effort; a failure only costs speed). | PUBLIC |
| `invalidate` | function | `def invalidate(name: str) -> None` | Drop one package's snapshot entry (hot reload / forced re-import). | PUBLIC |
| `capture_entry` | function | `def capture_entry(plugin: EncrePlugin, pkg: Any, stamp: str) -> dict[str, Any] \| None` | Build the snapshot entry for a freshly imported *plugin*. | PUBLIC |
| `LazyTool` | class | `class LazyTool` | Schema-complete stand-in that imports its plugin on first execution. | PUBLIC |
| `LazyGatewayAdapterSpec` | class | `class LazyGatewayAdapterSpec` | Data-complete connector spec that imports its package on first use. | PUBLIC |
| `LazyEaPlugin` | class | `class LazyEaPlugin` | Registered plugin shell whose code is imported on first tool call. | PUBLIC |
| `build_lazy_plugin` | function | `def build_lazy_plugin(pkg: Any, entry: dict[str, Any]) -> EncrePlugin \| None` | Rebuild a plugin shell from a snapshot entry, or ``None`` if unusable. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CACHE_FILENAME`, `_FORMAT_VERSION`, `_TOOL_ATTRS`, `_UNSAFE_METHODS`, `_PROBED_SURFACES`, `_LAZY_ENV`, `_LOCK`, `_lazy_enabled`, `_eager_reason`, `_overrides_on_activate`, `_RecordedGateway`, `_ProbeSurface`, `_adapter_spec_data`, `_capture_activation_adapters`, `_tool_spec`

## Module constants

| Name | Value |
|---|---|
| `_CACHE_FILENAME` | `'.discovery.json'` |
| `_FORMAT_VERSION` | `2` |
| `_TOOL_ATTRS` | `('name', 'description', 'input_schema', 'intents', 'category', 'triggers', 'always_available', 'max_result_size_chars', …` |
| `_UNSAFE_METHODS` | `('get_skills', 'get_hooks', 'get_backends', 'get_context_providers', 'get_ui_providers', 'get_gateway_adapters', 'get_me…` |
| `_PROBED_SURFACES` | `('tools', 'backends', 'loop', 'events', 'permissions', 'commands', 'sub_agents', 'templates', 'context_providers', 'ui_providers', 'ui_contributions', 'memory_stores', 'ws_handlers', 'http_routes', 'lifecycle', 'llm', 'watch_providers')` |
| `_LAZY_ENV` | `'ENCRE_PLUGIN_LAZY'` |
| `_LOCK` | `threading.RLock()` |

`watch_providers` is probed alongside the other non-replayable surfaces, so a plugin that registers watch providers in `on_activate` is marked eager instead of replaying from a stale snapshot.

## Classes

### `_RecordedGateway`

Visibility: **INTERNAL** · Activation host that records adapter registrations.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `plugin_register_gateway_adapter` | `def plugin_register_gateway_adapter(adapter: Any, source: str='') -> Any` |  | PUBLIC |

### `_ProbeSurface`

Visibility: **INTERNAL** · Any use of a non-gateway surface marks the activation unreplayable.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(recorder: _RecordedGateway, surface: str) -> None` |  | PUBLIC |
| `__getattr__` | `def __getattr__(item: str) -> Any` |  | PUBLIC |

### `LazyTool`

Visibility: **PUBLIC** · Schema-complete stand-in that imports its plugin on first execution.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(owner: LazyEaPlugin, spec: dict[str, Any]) -> None` |  | PUBLIC |
| `_resolve` | `def _resolve() -> Any` |  | INTERNAL |
| `__getattr__` | `def __getattr__(item: str) -> Any` |  | PUBLIC |
| `to_openai_format` | `def to_openai_format() -> dict[str, Any]` |  | PUBLIC |
| `to_anthropic_format` | `def to_anthropic_format() -> dict[str, Any]` |  | PUBLIC |
| `discovery_card` | `def discovery_card() -> dict[str, Any]` |  | PUBLIC |
| `execute` | `async def execute(**kwargs: Any) -> Any` |  | PUBLIC |
| `is_concurrency_safe` | `def is_concurrency_safe(input_data: dict[str, Any]) -> bool` |  | PUBLIC |
| `is_readonly` | `def is_readonly(input_data: dict[str, Any]) -> bool` |  | PUBLIC |
| `is_destructive` | `def is_destructive(input_data: dict[str, Any]) -> bool` |  | PUBLIC |
| `validate_input` | `def validate_input(args: dict[str, Any]) -> str \| None` |  | PUBLIC |
| `backfill_observable_input` | `def backfill_observable_input(args: dict[str, Any]) -> dict[str, Any]` |  | PUBLIC |
| `should_defer` | `def should_defer(context: dict[str, Any]) -> bool` |  | PUBLIC |
| `get_effective_path` | `def get_effective_path(args: dict[str, Any]) -> str \| None` |  | PUBLIC |

### `LazyGatewayAdapterSpec`

Visibility: **PUBLIC** · Data-complete connector spec that imports its package on first use.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(owner: LazyEaPlugin, data: dict[str, Any]) -> None` |  | PUBLIC |
| `adapter_factory` | `def adapter_factory(cfg: Any) -> Any` |  | PUBLIC |
| `check_fn` | `def check_fn() -> bool` |  | PUBLIC |
| `_validate` | `def _validate(cfg: Any) -> bool` |  | INTERNAL |

### `LazyEaPlugin` (EncrePlugin)

Visibility: **PUBLIC** · Registered plugin shell whose code is imported on first tool call.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(pkg: Any, entry: dict[str, Any]) -> None` |  | PUBLIC |
| `get_tools` | `def get_tools() -> list[Any]` |  | PUBLIC |
| `get_tool_meta` | `def get_tool_meta() -> list[dict[str, Any]]` |  | PUBLIC |
| `on_activate` | `def on_activate(context: Any=None) -> None` |  | PUBLIC |
| `resolved` | `@property def resolved() -> bool` |  | PUBLIC |
| `_ensure_real` | `def _ensure_real() -> EncrePlugin` |  | INTERNAL |
| `resolve_tool` | `def resolve_tool(name: str) -> Any` |  | PUBLIC |
| `resolve_adapter_spec` | `def resolve_adapter_spec(name: str) -> Any` | Return the real gateway adapter spec for *name*, importing once. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `package_stamp` | `def package_stamp(pkg: Any) -> str` | Cheap change stamp for one EA package directory (includes the `encre-plugin.sig` sidecar so re-signing invalidates the snapshot). | PUBLIC |
| `cache_path` | `def cache_path(root: Path) -> Path` |  | PUBLIC |
| `load_cache` | `def load_cache(root: Path) -> dict[str, dict[str, Any]]` | Return the in-memory snapshot for *root*, loading it on first use. | PUBLIC |
| `save_cache` | `def save_cache(root: Path, entries: dict[str, dict[str, Any]]) -> None` | Persist *entries* atomically (best effort; a failure only costs speed). | PUBLIC |
| `invalidate` | `def invalidate(name: str) -> None` | Drop one package's snapshot entry (hot reload / forced re-import). | PUBLIC |
| `capture_entry` | `def capture_entry(plugin: EncrePlugin, pkg: Any, stamp: str) -> dict[str, Any] \| None` | Build the snapshot entry for a freshly imported *plugin*. | PUBLIC |
| `build_lazy_plugin` | `def build_lazy_plugin(pkg: Any, entry: dict[str, Any]) -> EncrePlugin \| None` | Rebuild a plugin shell from a snapshot entry, or ``None`` if unusable. | PUBLIC |
