# `harness/encre/pluginapi/__init__.py`

**Purpose** — Frozen public plugin API for third-party Encre plugins.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 83 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | — |

> Import boundary: `Platform`, `PlatformConfig` and `GatewayAdapterSpec` come
> from `encre.contracts.gateway`, not from the product gateway, so
> `import encre.pluginapi` pulls nothing from `core/encre_agent`. `load_gateway_config`
> is resolved lazily through the `pluginapi.gateway` facade (source list
> includes `encre_agent.gateway.config`), so a plugin that never touches it never
> loads the product layer.
| Source | [__init__.py](../../../harness/encre/pluginapi/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `describe` | function | `def describe(registry: Any = None) -> dict[str, Any]` | Full machine-readable plugin API description. | EXPOSED |
| `surfaces` | function | `def surfaces() -> list[dict[str, Any]]` | Every `PluginContext` surface, permission token, API class and method signatures. | EXPOSED |
| `seams` | function | `def seams(registry: Any = None) -> list[dict[str, Any]]` | Capability seams with the live provider when available. | EXPOSED |
| `manifest` | function | `def manifest() -> dict[str, Any]` | `PluginManifest` fields and permission tokens. | EXPOSED |
| `symbol` | function | `def symbol(name: str) -> dict[str, Any] \| None` | Real signature of one exported plugin API symbol. | EXPOSED |

## Internal-only symbols

Do not import these across components: none

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `__getattr__` | `def __getattr__(name: str)` |  | INTERNAL |
| `__dir__` | `def __dir__() -> list[str]` |  | INTERNAL |

## Flagship hardening (2026-12-27)

- The facade preloads all 19 subfacade modules before `install_facade(globals(), _EXPORTS, __all__, subfacies=...)`; `_describe` is installed before sealing and the public namespace is reduced to the explicit allowlist. `sdk/backend/pluginapi.pyi` and `sdk/dist/backend/pluginapi.pyi` both include `ssh`.
- Connector unification exports: `PluginKind`, `ConnectorKind`, `connector_entry` (from `encre.plugins.types`) and `connector_spec` (via the plugin_manage facade from `encre.plugins.packaging`).
