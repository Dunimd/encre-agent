# `harness/encre/plugins/_discovery_ea_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 608 lines |
| Tag | — |
| `__all__` | — |
| Source | [_discovery_ea_part.py](../../../harness/encre/plugins/_discovery_ea_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_PluginDiscoveryEaMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins')` |

## Classes

### `_PluginDiscoveryEaMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `discover_all` | `def discover_all(wait: bool=True) -> int` | Run all discovery mechanisms (single-flight, batch-coalesced notification). Returns count of newly found plugins. | PUBLIC |
| `_discover_all_once` | `def _discover_all_once(wait: bool=True) -> int` | One discovery pass under the single-flight lock; emits the batch notification and runs or starts auto-activation according to *wait*. | INTERNAL |
| `_start_background_auto_activation` | `def _start_background_auto_activation() -> None` | Start the single `ea-auto-activate` daemon that reuses `_activate_auto_plugins` for `discover_all(wait=False)`. | INTERNAL |
| `set_reactivate_on_discover` | `def set_reactivate_on_discover(name: str) -> None` | Queue *name* for re-activation after the next :meth:`discover_all`. | PUBLIC |
| `_activate_auto_plugins` | `def _activate_auto_plugins(*, builtins_only: bool=False, skip_builtins: bool=False) -> None` | The single auto-activation wave scheduler (serialized by `_activate_all_lock`); handles enabled eligible plugins and the hot-reload queue, with optional builtins-only / skip-builtins filtering for staged startup. | INTERNAL |
| `_discover_builtin_plugins` | `def _discover_builtin_plugins() -> None` | Register the plugins that ship inside the harness itself. | INTERNAL |
| `_discover_ea_packages` | `def _discover_ea_packages() -> None` | Discover bundled EA packages by scanning the ``ea_tools/`` tree. | INTERNAL |
| `_register_ea_snapshot` | `def _register_ea_snapshot(pkg: Any, snapshot: dict[str, Any], stamp: str) -> bool` | Register a plugin from a cached discovery snapshot without importing package code. | INTERNAL |
| `_register_ea_outcome` | `def _register_ea_outcome(pkg: Any, outcome: Any, stamp: str) -> None` | Register one fresh EA scan outcome into the registry and discovery snapshot. | INTERNAL |
| `discover_package` | `def discover_package(pkg_dir: str \| Path) -> bool` | Register one package directory through the same scan/trust/tier rules as full discovery (backing canonical install finalization); returns True when registered. | PUBLIC |
| `_finalize_ea_plugin` | `def _finalize_ea_plugin(plugin: EncrePlugin, pkg: Any) -> bool` | Stamp EA package metadata onto a plugin instance and register it. | INTERNAL |
| `_register_ea_user_package` | `def _register_ea_user_package(pkg: Any) -> None` | Integrity-check and SDK-scan a third-party EA package, then register a `_ProcessLazyPlugin` directly (no PENDING shell; unisolated guarded fallback when the native sandbox is unavailable and no isolation was declared). | INTERNAL |

## 2026-12-27 fail-closed isolation defaults

Removed the unconditional user-package overrides `require_isolation=False` / `allow_unisolated=True`. EA packages now inherit `PluginManifest` fail-closed defaults (`require_isolation=True`, `allow_unisolated=False`); a package explicitly declaring otherwise keeps its own manifest values.

## 2026-12-27 unified manifest projection and untrusted isolation

- `_EA_TOOL_MANIFEST_KEYS` and `_apply_ea_tool_manifest(manifest, tool_ea, *, extra_keys=())` are the single `[tool.ea]` projection used by both trusted/package paths and `_register_ea_user_package` (previously two duplicated copy loops).
- For untrusted (`tier == "user"`) manifests the helper ignores self-declared isolation flags and forces `require_isolation=True`, `allow_unisolated=False`; trusted tiers keep declared values. Other keys copy only when the manifest has the attribute.
- `_register_ea_user_package` still forces `transport="process"` and registers an inert lazy shell; package code is never imported at discovery time.
- Regression: `harness/tests/test_convergence_and_isolation_core.py::test_untrusted_ea_manifest_cannot_opt_out_of_isolation`.


## 2026-12-27 runtime requirement projection

- `_EA_TOOL_MANIFEST_KEYS` also projects `requires_bins`, `binaries`, `bootstrap`, `bin_probes`, `env` and `auth` from `[tool.ea]` onto `PluginManifest`; activation schedules `bootstrap.ensure_plugin_requirements` for manifests that declare them and materialises saved auth records.

## Discovery & activation scheduling (2026-12-31)

- The streaming activation pool (`begin_stream_activation` / `finish_stream_activation`) is gone. `_discover_all_once` runs inside one change-notification batch, registers snapshot hits and eager outcomes through the shared helpers, and then:
  - `wait=True`: calls `_activate_auto_plugins()` synchronously under `_activate_all_lock`, so discovery and auto-activation finish in dependency-safe waves.
  - `wait=False`: activates built-ins synchronously, publishes the state, and starts one background daemon thread (`_start_background_auto_activation`) that reuses the same `_activate_auto_plugins()` scheduler; repeated non-waiting discoveries never stack extra activation pools.
- `discover_package(pkg_dir)` applies the same single-package scan (`scan_ea_package`) and registration outcome as full discovery, letting install finalization register one new/updated package instead of rescanning all packages.
- `discover_all` stays single-flight: concurrent callers wait on the running scan and return 0, with same-thread re-entry short-circuited, so warmup/hot-reload/ensure-loaded never launch overlapping import sweeps.
- The async convenience wrappers `adiscover_all` / `aactivate_all` are removed: async callers go through `encre.plugins.guard.run_plugin_operation(...)` around the synchronous canonical methods.