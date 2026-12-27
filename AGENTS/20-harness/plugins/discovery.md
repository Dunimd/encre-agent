# `harness/encre/plugins/discovery.py`

**Purpose** — Plugin discovery / loading collaborator for :class:`PluginRegistry`.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 369 lines |
| Tag | — |
| `__all__` | — |
| Source | [discovery.py](../../../harness/encre/plugins/discovery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginDiscovery` | class | `class PluginDiscovery` | Mixin: plugin discovery and loading for a registry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_HOST_DIST_NAMES`, `_is_host_distribution`, `_entry_point_module_name`, `_candidate_site_roots`, `_entry_point_source_files`, `_entry_point_loader`, `_entry_points_in`

## Module constants

| Name | Value |
|---|---|
| `_ENTRY_POINT_GROUP` | `'encre.plugins'` |
| `_EA_ENTRY_POINT_GROUP` | `'ea.plugins'` |
| `_EA_PACKAGE_DIR_PREFIXES` | `PLUGIN_PACKAGE_PREFIXES` (`('ea-skill-', 'ea-connector-', 'ea-tool-', 'ea-plugin-')`) |
| `_IMPORT_LOCK` | `threading.RLock()` — serialises EA package imports; `sys.modules` purging plus `importlib.invalidate_caches()` is process-global, and one thread clearing it while another imports makes the path importer raise `KeyError` on a `sys.path` entry |

## Classes

### `PluginDiscovery`

Visibility: **PUBLIC** · Mixin: plugin discovery and loading for a registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `discover_all` | `def discover_all() -> int` | Run all discovery mechanisms. Returns count of newly found plugins; notifies change listeners when any were found. | PUBLIC |
| `adiscover_all` | `async def adiscover_all() -> int` | Async variant of :meth:`discover_all`. | PUBLIC |
| `set_reactivate_on_discover` | `def set_reactivate_on_discover(name: str) -> None` | Queue *name* for re-activation after the next :meth:`discover_all`. | PUBLIC |
| `_discover_entry_points` | `def _discover_entry_points() -> None` | Discover plugins registered via pip entry points. | INTERNAL |
| `_discover_ea_entry_points` | `def _discover_ea_entry_points() -> None` | Discover third-party EA plugins registered via the ``ea.plugins`` entry-point group. | INTERNAL |
| `_register_entry_point_shell` | `def _register_entry_point_shell(ep: Any) -> None` | Statically SDK-scan an entry point and register a `_ProcessLazyPlugin` directly (no PENDING shell). | INTERNAL |

## Phase 6.1 additions

- `PluginDiscovery._discover_builtin_plugins()` registers the plugins shipped inside `encre-harness` (`encre.builtin_plugins.iter_builtin_plugins()`) before every other source, forcing `source=PluginSource.MANDATORY` / `tier="mandatory"`. A broken built-in is logged and skipped.

## EA install root ownership

The data plugin directory (`<data_root>/plugins`) is the EA install root that
`_discover_ea_packages()` already walks. `discover_all()` therefore calls
`_discover_directory(..., skip_ea_packages=True)` for it: `ea-tool-*`,
`ea-skill-*`, `ea-plugin-*` and `ea-connector-*` directories are owned by the EA
scanner (bundled tiers eagerly, third-party EA packages as normal registered
plugin shells auto-activated without a PENDING confirmation step, per
`ea_scan`), while the generic scan only handles the other layouts living in the
same tree (single-file plugins, plain plugin directories without an EA prefix).
Without that guard the generic scan could re-import a market-installed package
eagerly and register a duplicate `DISCOVERED` instance at `source=USER` outside
the EA scanner's ownership.

## Third-party registration

- EA packages: `_register_ea_user_package` (formerly `_register_pending_ea`)
  performs integrity + SDK static scanning and registers `_ProcessLazyPlugin`
  directly; no PENDING shell or `_pending` entry is created. On Windows user
  directories where the native AppContainer sandbox is unavailable, packages
  without an explicit isolation declaration fall back to the guarded
  unisolated subprocess transport.
- Entry points: `_register_entry_point_shell` registers a `_ProcessLazyPlugin`
  after static SDK scanning with the same defaults; it never writes `_pending`.
- `PluginState.PENDING` / `pending_plugins()` remain only as legacy
  compatibility shells for callers; default discovery no longer produces
  pending plugins.

## Plugin-only contributions (sync)

- `_attach_packaged_contributions(manifest, pkg)` mirrors packaged skills/rules into `contributes.skills` / `contributes.rules` and unions `provides_skills` / `provides_rules`; called for both EA finalize and pending branches. Pending shells expose no rule contributions until finalized.

## 2026-12-27 fail-closed isolation defaults

Third-party entry-point manifests now inherit `PluginManifest` defaults (`require_isolation=True`, `allow_unisolated=False`) instead of hardcoding `require_isolation=False` / `allow_unisolated=True`.
