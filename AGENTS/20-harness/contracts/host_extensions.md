# `harness/encre/contracts/host_extensions.py`

**Purpose** — Host extension registry shared by the host layer and plugin SDK.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 83 lines |
| Tag | — |
| `__all__` | host_owns_namespace, register_host_namespaces, register_host_sources, registered_host_sources |
| Source | [host_extensions.py](../../../harness/encre/contracts/host_extensions.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register_host_sources` | function | `def register_host_sources(key: str, sources: tuple[str, ...]) -> None` | Record host-layer module candidates for an optional SDK group. | PUBLIC |
| `registered_host_sources` | function | `def registered_host_sources(key: str) -> tuple[str, ...]` | Return the registered module candidates for source group *key*. | PUBLIC |
| `register_host_namespaces` | function | `def register_host_namespaces(namespaces: tuple[str, ...]) -> None` | Register host-owned top-level module namespaces for facade sealing. | PUBLIC |
| `host_owns_namespace` | function | `def host_owns_namespace(module: str) -> bool` | Return whether *module* belongs to a host-owned namespace. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_REGISTERED_SOURCES` | `{}` |
| `_OWNED_NAMESPACES` | `{'encre'}` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_host_sources` | `def register_host_sources(key: str, sources: tuple[str, ...]) -> None` | Record host-layer module candidates for an optional SDK group. | PUBLIC |
| `registered_host_sources` | `def registered_host_sources(key: str) -> tuple[str, ...]` | Return the registered module candidates for source group *key*. | PUBLIC |
| `register_host_namespaces` | `def register_host_namespaces(namespaces: tuple[str, ...]) -> None` | Register host-owned top-level module namespaces for facade sealing. | PUBLIC |
| `host_owns_namespace` | `def host_owns_namespace(module: str) -> bool` | Return whether *module* belongs to a host-owned namespace. | PUBLIC |

## Dependency boundary

- The product layer registers its optional backing modules and namespace root here through this base contract; it never imports `encre.pluginapi`.
- The SDK resolver reads this registry lazily when a plugin accesses an optional facade export. Dependency direction stays `product -> base contracts <- plugin SDK <- plugins`.
- `arch_check.py` rejects `encre.pluginapi` imports in harness core modules and `core/encre_agent`.