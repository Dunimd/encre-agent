# `harness/encre/plugins/_discovery_ea_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 463 lines |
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
| `discover_all` | `def discover_all() -> int` | Run all discovery mechanisms. Returns count of newly found plugins. | PUBLIC |
| `adiscover_all` | `async def adiscover_all() -> int` | Async variant of :meth:`discover_all`. | PUBLIC |
| `set_reactivate_on_discover` | `def set_reactivate_on_discover(name: str) -> None` | Queue *name* for re-activation after the next :meth:`discover_all`. | PUBLIC |
| `_activate_auto_plugins` | `def _activate_auto_plugins() -> None` | Auto-activate every discovered plugin not opted out (default policy; `is_builtin` or `plugin_auto_activate_enabled`). | INTERNAL |
| `_discover_builtin_plugins` | `def _discover_builtin_plugins() -> None` | Register the plugins that ship inside the harness itself. | INTERNAL |
| `_discover_ea_packages` | `def _discover_ea_packages() -> None` | Discover bundled EA packages by scanning the ``ea_tools/`` tree. | INTERNAL |
| `_finalize_ea_plugin` | `def _finalize_ea_plugin(plugin: EncrePlugin, pkg: Any) -> bool` | Stamp EA package metadata onto a plugin instance and register it. | INTERNAL |
| `_register_ea_user_package` | `def _register_ea_user_package(pkg: Any) -> None` | Integrity-check and SDK-scan a third-party EA package, then register a `_ProcessLazyPlugin` directly (no PENDING shell; unisolated guarded fallback when the native sandbox is unavailable and no isolation was declared). | INTERNAL |

## 2026-12-27 fail-closed isolation defaults

Removed the unconditional user-package overrides `require_isolation=False` / `allow_unisolated=True`. EA packages now inherit `PluginManifest` fail-closed defaults (`require_isolation=True`, `allow_unisolated=False`); a package explicitly declaring otherwise keeps its own manifest values.

## 2026-12-27 unified manifest projection and untrusted isolation

- `_EA_TOOL_MANIFEST_KEYS` and `_apply_ea_tool_manifest(manifest, tool_ea, *, extra_keys=())` are the single `[tool.ea]` projection used by both trusted/package paths and `_register_ea_user_package` (previously two duplicated copy loops).
- For untrusted (`tier == "user"`) manifests the helper ignores self-declared isolation flags and forces `require_isolation=True`, `allow_unisolated=False`; trusted tiers keep declared values. Other keys copy only when the manifest has the attribute.
- `_register_ea_user_package` still forces `transport="process"` and registers an inert lazy shell; package code is never imported at discovery time.
- Regression: `harness/tests/test_convergence_and_isolation_flagship.py::test_untrusted_ea_manifest_cannot_opt_out_of_isolation`.


## 2026-12-27 runtime requirement projection

- `_EA_TOOL_MANIFEST_KEYS` also projects `requires_bins`, `binaries`, `bootstrap`, `bin_probes`, `env` and `auth` from `[tool.ea]` onto `PluginManifest`; activation schedules `bootstrap.ensure_plugin_requirements` for manifests that declare them and materialises saved auth records.

## Streaming discovery activation

discover_all calls egin_stream_activation() before scanning and inish_stream_activation() before the final auto-activate backstop. Snapshot hits register immediately; eager packages are imported in a bounded pool and each s_completed future is finalized, registered and submitted for activation immediately. egister() triggers parallel activation (up to 8 workers), with dependency-blocked plugins parked until their dependencies reach ACTIVATED.

discover_all is single-flight: concurrent callers wait on the running scan and return 0, with same-thread re-entry short-circuited, so warmup/hot-reload/ensure-loaded never launch overlapping import sweeps.