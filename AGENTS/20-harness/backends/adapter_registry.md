# `harness/encre/backends/adapter_registry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 179 lines |
| Tag | — |
| `__all__` | — |
| Source | [adapter_registry.py](../../../harness/encre/backends/adapter_registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AdapterRegistry` | class | `class AdapterRegistry` | Holds the backend adapters keyed by their unique ``name``. | PUBLIC |
| `register_backend_adapter` | function | `def register_backend_adapter(adapter: Any) -> None` | Public drop-in API: register ``adapter`` on the default registry. | PUBLIC |
| `unregister_backend_adapter` | function | `def unregister_backend_adapter(name: str) -> bool` | Remove ``name`` from the default registry (reversible counterpart). | PUBLIC |

## Classes

### `AdapterRegistry`

Visibility: **PUBLIC** · Holds the backend adapters keyed by their unique ``name``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `register` | `def register(adapter: Any) -> None` | Register ``adapter`` under its ``name``. | PUBLIC |
| `unregister` | `def unregister(name: str) -> bool` | Remove the adapter registered under ``name``. | PUBLIC |
| `get` | `def get(name: str) -> Any \| None` | Return the adapter registered under ``name`` (``None`` if absent). | PUBLIC |
| `all` | `def all() -> list[Any]` | Return all registered adapters in registration order. | PUBLIC |
| `names` | `def names() -> list[str]` | Return all registered adapter names in registration order. | PUBLIC |
| `resolve` | `def resolve(config: BackendConfig) -> BaseBackend` | Dispatch ``config`` to the first adapter whose ``matches`` wins. | PUBLIC |
| `model_info` | `def model_info(model_name: str, config: BackendConfig \| None=None) -> ModelInfo \| None` | First ``model_info`` enrichment offered by any adapter. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_backend_adapter` | `def register_backend_adapter(adapter: Any) -> None` | Public drop-in API: register ``adapter`` on the default registry. | PUBLIC |
| `unregister_backend_adapter` | `def unregister_backend_adapter(name: str) -> bool` | Remove ``name`` from the default registry (reversible counterpart). | PUBLIC |
