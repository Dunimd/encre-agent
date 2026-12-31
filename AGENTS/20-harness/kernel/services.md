# `harness/encre/kernel/services.py`

**Purpose** — Process-wide service locator owned by the kernel.

| Field | Value |
|---|---|
| Package | `harness.encre.kernel` |
| Size | 406 lines |
| Tag | — |
| Source | [services.py](../../../harness/encre/kernel/services.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SecretCodec` | class (Protocol) | `class SecretCodec(Protocol)` | Structural contract for per-field secret protection codecs. | EXPOSED |
| `shared_skill_registry_raw` | function | `def shared_skill_registry_raw() -> Any` | Return the shared skill registry **without** loading any skills. | EXPOSED |
| `shared_plugin_registry_raw` | function | `def shared_plugin_registry_raw() -> Any` | Return the shared plugin registry without triggering discovery. | EXPOSED |
| `shared_plugin_registry` | function | `def shared_plugin_registry() -> Any` | Return the shared plugin registry, running discovery exactly once. | EXPOSED |
| `ensure_plugins_discovered` | function | `def ensure_plugins_discovered(registry: Any) -> None` | Run ``registry.discover_all()`` exactly once per process. | PUBLIC |
| `install_shared_plugin_registry` | function | `def install_shared_plugin_registry(registry: Any, *, discovered: bool=True) -> None` | Install ``registry`` as the process-wide plugin registry. | EXPOSED |
| `host_scoped_call` | function | `def host_scoped_call(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any` | Run a trusted host-owned operation with the active guard scope suspended. | EXPOSED |
| `reset_shared_services` | function | `def reset_shared_services() -> None` | Clear every shared slot (test isolation; not for production use). | EXPOSED |
| `set_persona_provider` | function | `def set_persona_provider(provider: Any \| None) -> None` | Register (or clear) the host persona factory `(memory_dir) -> (profile_system, soul_system)`. | EXPOSED |
| `create_persona` | function | `def create_persona(memory_dir: str \| None=None) -> tuple[Any \| None, Any \| None]` | Build the persona systems through the injected provider; `(None, None)` when none is registered. | EXPOSED |
| `set_profile_provider` | function | `def set_profile_provider(provider: Any \| None) -> None` | Register (or clear) the host user-profile factory `(memory_dir) -> profile_system`. | EXPOSED |
| `create_profile` | function | `def create_profile(memory_dir: str) -> Any` | Build the user-profile system through the injected factory; raises `RuntimeError` when none is registered. | EXPOSED |
| `set_store` | function | `def set_store(store: Any \| None) -> None` | Install the host storage implementation (`StorePort`), or `None` to fall back to a fresh in-memory store. | EXPOSED |
| `get_store` | function | `def get_store() -> Any` | Return the active store, creating the in-memory default on first use. | EXPOSED |
| `set_gateway_hook_provider` | function | `def set_gateway_hook_provider(provider: Any \| None) -> None` | Register the host gateway-hook registry factory, or `None` to clear it. | EXPOSED |
| `get_gateway_hook_registry` | function | `def get_gateway_hook_registry() -> Any \| None` | Return the host hook registry, or `None` when no host registered one. | EXPOSED |
| `set_secret_codec` | function | `def set_secret_codec(codec: SecretCodec \| None) -> None` | Install the host codec used for individual secret values (provider API keys); identity by default. | EXPOSED |
| `protect_secret` | function | `def protect_secret(value: str) -> str` | Protect one secret value with the host codec. | EXPOSED |
| `unprotect_secret` | function | `def unprotect_secret(value: str) -> str` | Recover one secret value; returns the input unchanged when it cannot. | EXPOSED |
| `set_summary_db_provider` | function | `def set_summary_db_provider(factory: Any \| None) -> None` | Install the host factory for the per-session SQLite summary sidecar. | EXPOSED |
| `create_summary_db` | function | `def create_summary_db(session_dir: str) -> Any \| None` | Create the host summary DB, or `None` when no factory is registered. | EXPOSED |
| `set_skill_registry_factory` | function | `def set_skill_registry_factory(factory: Callable[[], Any] \| None) -> None` | Register (or clear) the factory building the default skill registry. | PUBLIC |
| `set_plugin_registry_factory` | function | `def set_plugin_registry_factory(factory: Callable[[], Any] \| None) -> None` | Register (or clear) the factory building the default plugin registry. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_LOCK` | `threading.Lock()` |
| `_PLUGIN_DISCOVERY_LOCK` | `threading.Lock()` |
| `_PLUGINS_DISCOVERED` | `False` |
| `_PERSONA_PROVIDER` | `None` |
| `_PROFILE_PROVIDER` | `None` |
| `_STORE` | `None` |
| `_SECRET_CODEC` | `None` |
| `_SUMMARY_DB_PROVIDER` | `None` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `shared_skill_registry_raw` | `def shared_skill_registry_raw() -> Any` | Return the shared skill registry **without** loading any skills. | EXPOSED |
| `shared_plugin_registry_raw` | `def shared_plugin_registry_raw() -> Any` | Return the shared plugin registry without triggering discovery. | EXPOSED |
| `shared_plugin_registry` | `def shared_plugin_registry() -> Any` | Return the shared plugin registry, running discovery exactly once. | EXPOSED |
| `ensure_plugins_discovered` | `def ensure_plugins_discovered(registry: Any) -> None` | Run ``registry.discover_all()`` exactly once per process. | PUBLIC |
| `install_shared_plugin_registry` | `def install_shared_plugin_registry(registry: Any, *, discovered: bool=True) -> None` | Install ``registry`` as the process-wide plugin registry. | EXPOSED |
| `host_scoped_call` | `def host_scoped_call(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any` | Run a trusted host-owned operation with the active guard scope suspended. | EXPOSED |
| `reset_shared_services` | `def reset_shared_services() -> None` | Clear every shared slot (test isolation; not for production use). | EXPOSED |
| `set_persona_provider` | `def set_persona_provider(provider: Any \| None) -> None` | Register (or clear) the host persona factory. | EXPOSED |
| `create_persona` | `def create_persona(memory_dir: str \| None=None) -> tuple[Any \| None, Any \| None]` | Build the persona systems through the injected provider. | EXPOSED |
| `set_store` | `def set_store(store: Any \| None) -> None` | Install the host storage implementation (or reset to the default). | EXPOSED |
| `get_store` | `def get_store() -> Any` | Return the active store, creating the in-memory default on first use. | EXPOSED |
| `set_secret_codec` | `def set_secret_codec(codec: SecretCodec \| None) -> None` | Install the host secret-value codec. | EXPOSED |
| `protect_secret` | `def protect_secret(value: str) -> str` | Protect one secret value with the host codec. | EXPOSED |
| `unprotect_secret` | `def unprotect_secret(value: str) -> str` | Recover one secret value; identity on failure. | EXPOSED |
| `set_summary_db_provider` | `def set_summary_db_provider(factory: Any \| None) -> None` | Install the per-session SQLite sidecar factory. | EXPOSED |
| `create_summary_db` | `def create_summary_db(session_dir: str) -> Any \| None` | Create the sidecar, or `None` when unavailable. | EXPOSED |

## `SecretCodec`

Structural contract (`Protocol`) for per-field secret protection codecs installed through
`set_secret_codec`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `protect` | `def protect(value: str) -> str` | Return the protected representation of `value`. | PUBLIC |
| `unprotect` | `def unprotect(value: str) -> str` | Recover the plaintext of a protected `value`. | PUBLIC |
