# `core/encre_agent/gateway/platform_registry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 508 lines |
| Tag | — |
| `__all__` | — |
| Source | [platform_registry.py](../../../core/encre_agent/gateway/platform_registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PlatformEntry` | class | `class PlatformEntry` | Metadata and factory for a single platform adapter. | PUBLIC |
| `GatewayAdapterSpec` | class | `class GatewayAdapterSpec` | Plugin-side description of one IM connector adapter (S8 contract). | PUBLIC |
| `register_plugin_adapter` | function | `def register_plugin_adapter(spec: Any, plugin_name: str) -> str` | Bridge one plugin-provided connector spec into the platform registry. | PUBLIC |
| `PlatformRegistry` | class | `class PlatformRegistry` | Central registry of platform adapters. | PUBLIC |

## Classes

### `PlatformEntry`

Visibility: **PUBLIC** · Metadata and factory for a single platform adapter.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `label` | `str` | `` |
| `platform` | `Platform \| str` | `` |
| `adapter_factory` | `Callable[[PlatformConfig], Any]` | `` |
| `check_fn` | `Callable[[], bool]` | `` |
| `validate_config` | `Optional[Callable[[PlatformConfig], bool]]` | `None` |
| `required_env` | `list[str]` | `field(default_factory=list)` |
| `install_hint` | `str` | `''` |
| `source` | `str` | `'builtin'` |
| `plugin_name` | `str` | `''` |
| `max_message_length` | `int` | `0` |
| `platform_hint` | `str` | `''` |
| `emoji` | `str` | `'🔌'` |
| `allowed_users_env` | `str` | `''` |
| `allow_all_env` | `str` | `''` |
| `ui` | `dict` | `field(default_factory=dict)` |

### `GatewayAdapterSpec`

Visibility: **PUBLIC** · Plugin-side description of one IM connector adapter (S8 contract).

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `label` | `str` | `` |
| `adapter_factory` | `Callable[[PlatformConfig], Any]` | `` |
| `check_fn` | `Callable[[], bool]` | `` |
| `platform` | `Platform \| str` | `None` |
| `validate_config` | `Optional[Callable[[PlatformConfig], bool]]` | `None` |
| `required_env` | `list[str]` | `field(default_factory=list)` |
| `install_hint` | `str` | `''` |
| `max_message_length` | `int` | `0` |
| `platform_hint` | `str` | `''` |
| `emoji` | `str` | `'🔌'` |
| `plugin_name` | `str` | `''` |
| `ui` | `dict` | `field(default_factory=dict)` |

### `PlatformRegistry`

Visibility: **PUBLIC** · Central registry of platform adapters.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Create both lookup tables empty, deferring all discovery to startup. | PUBLIC |
| `register_deferred` | `def register_deferred(name: str, loader: Callable[[], None], label: str \| None=None) -> None` | Register a lazy loader for a platform not yet imported. | PUBLIC |
| `_resolve` | `def _resolve(name: str) -> None` | Run the deferred loader for a name if one is pending. | INTERNAL |
| `_resolve_all` | `def _resolve_all() -> None` | Run every pending deferred loader. | INTERNAL |
| `register` | `def register(entry: PlatformEntry) -> None` | Register a platform adapter entry. | PUBLIC |
| `unregister` | `def unregister(name: str) -> bool` | Remove a platform entry. Returns True if it existed. | PUBLIC |
| `get` | `def get(name: str) -> Optional[PlatformEntry]` | Look up a platform entry by name. | PUBLIC |
| `ensure_loaded` | `def ensure_loaded(name: str) -> None` | Promote a deferred platform to a concrete entry, importing its module. | PUBLIC |
| `all_entries` | `def all_entries(resolve: bool=True) -> list[PlatformEntry]` | Return all registered platform entries. | PUBLIC |
| `pending_labels` | `def pending_labels() -> dict[str, str]` | Return display labels for platforms still deferred (not imported). | PUBLIC |
| `plugin_entries` | `def plugin_entries() -> list[PlatformEntry]` | Return only plugin-registered entries. | PUBLIC |
| `is_registered` | `def is_registered(name: str) -> bool` | Check if a platform is registered (including deferred). | PUBLIC |
| `create_adapter` | `def create_adapter(name: str, config: PlatformConfig) -> Optional[Any]` | Create an adapter instance for the given platform name. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_plugin_adapter` | `def register_plugin_adapter(spec: Any, plugin_name: str) -> str` | Bridge one plugin-provided connector spec into the platform registry. | PUBLIC |
