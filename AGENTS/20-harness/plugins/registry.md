# `harness/encre/plugins/registry.py`

**Purpose** — Discovers, loads, and manages lifecycle of Encre plugins.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 1081 lines |
| Tag | — |
| `__all__` | — |
| Source | [registry.py](../../../harness/encre/plugins/registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginRegistry` | class | `class PluginRegistry` | Discovers, loads, and manages lifecycle of encre plugins. | PUBLIC |
| `get_shared_plugin_registry_raw` | function | `def get_shared_plugin_registry_raw() -> PluginRegistry` | Return the shared plugin registry without triggering discovery. | PUBLIC |
| `get_shared_plugin_registry` | function | `def get_shared_plugin_registry() -> PluginRegistry` | Return the shared plugin registry, running discovery exactly once. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_ENTRY_POINT_GROUP` | `'encre.plugins'` |
| `_EA_ENTRY_POINT_GROUP` | `'ea.plugins'` |

## Classes

### `PluginRegistry` (PluginResources, PluginActivation, PluginDiscovery)

Visibility: **PUBLIC** · Discovers, loads, and manages lifecycle of encre plugins.

| Field | Type | Default |
|---|---|---|
| `agent_host` | `PluginHost \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_activation_lock` | `def _activation_lock(name: str) -> threading.RLock` | Return the per-plugin activation mutex (created on first use). | INTERNAL |
| `add_change_listener` | `def add_change_listener(listener: Callable[[], None]) -> None` | Register a callback fired after the plugin set changes. | PUBLIC |
| `remove_change_listener` | `def remove_change_listener(listener: Callable[[], None]) -> None` | Unregister a callback added with add_change_listener. | PUBLIC |
| `_notify_plugins_changed` | `def _notify_plugins_changed() -> None` | Notify listeners of a plugin set change; listener errors are logged and re-entrant notifications dropped. | INTERNAL |
| `count` | `@property def count() -> int` |  | PUBLIC |
| `active_count` | `@property def active_count() -> int` |  | PUBLIC |
| `plugin_state` | `def plugin_state(name: str) -> PluginState \| None` | Return the explicit lifecycle state of a plugin, or ``None``. | PUBLIC |
| `host` | `@property def host() -> PluginHost` | The registry-owned plugin host. | PUBLIC |
| `attach_host` | `def attach_host(host: PluginHost) -> None` | Attach an application-owned PluginHost (e.g. the server's). | PUBLIC |
| `default_host_dict` | `def default_host_dict() -> dict[str, Any]` | Build the surface→host mapping for the registry's own host. | PUBLIC |
| `pending_lazy` | `def pending_lazy() -> list[str]` | Return names of plugins waiting for an activation event. | PUBLIC |
| `register` | `def register(plugin: EncrePlugin) -> None` | Register a plugin instance directly; notifies listeners (coalesced inside change batches) and invalidates caches. | PUBLIC |
| `_begin_change_batch` | `def _begin_change_batch() -> None` | Suppress per-plugin change notifications until the matching `_end_change_batch` (re-entrant depth counter). | INTERNAL |
| `_end_change_batch` | `def _end_change_batch() -> bool` | Leave a change batch; returns True when the outermost batch has deferred changes to flush. | INTERNAL |
| `unregister` | `def unregister(name: str) -> bool` | Remove a plugin from the registry and deactivate it if needed; refuses built-in plugins (returns False). | PUBLIC |
| `get` | `def get(name: str) -> EncrePlugin \| None` | Return the registered plugin with the given name, or None. | PUBLIC |
| `get_manifest` | `def get_manifest(name: str) -> PluginManifest \| None` | Return the manifest for a registered plugin, or None. | PUBLIC |
| `is_builtin` | `def is_builtin(name: str) -> bool` | True when *name* identifies a non-removable built-in plugin. | PUBLIC |
| `connector_provider_plugin` | `def connector_provider_plugin(kind: ConnectorKind \| str, connector_name: str) -> str \| None` | Name of the registered plugin whose manifest `provides_connectors` declares *connector_name* for *kind* (`im` / `mcp`). | PUBLIC |
| `connector_owner_plugin` | `def connector_owner_plugin(kind: ConnectorKind \| str, connector_name: str) -> str \| None` | Owner plugin when a connector of *kind* is embedded in a standard plugin package (not a product-generated standalone connector package); `None` when unclaimed or generated. | PUBLIC |
| `list_all` | `def list_all() -> list[PluginManifest]` | Return manifests for every registered plugin. | PUBLIC |
| `list_activated` | `def list_activated() -> list[str]` | Return the sorted names of currently activated plugins. | PUBLIC |
| `list_failed` | `def list_failed() -> dict[str, str]` | Return a mapping of plugin name to the error that caused load failure. | PUBLIC |
| `list_plugin_summaries` | `def list_plugin_summaries() -> list[dict[str, Any]]` | Lightweight plugin list (name/version/state/tier/source/installed/enabled/display_name/description/icon/requires_bins/error/hidden) without bin/auth/options probes; backs `manage(action="plugin_list")`. | PUBLIC |
| `_present_on_disk` | `def _present_on_disk(manifest: PluginManifest, parent_stamps: dict[str, tuple[int, int, int]] \| None=None) -> bool` | True when *manifest* describes a package on disk; snapshot callers share one stat per parent directory. | INTERNAL |
| `snapshot_states` | `def snapshot_states() -> list[dict[str, Any]]` | Return a JSON-friendly lifecycle snapshot of every registered plugin (adds `hidden: true` for internal plugins); probes `bin_status_map` and `auth_status` concurrently before rendering rows. | PUBLIC |
| `tool_owner` | `def tool_owner(tool_name: str) -> str \| None` | Name of the activated plugin that provides ``tool_name``. | PUBLIC |
| `_build_owner_map` | `def _build_owner_map() -> dict[str, str]` | Build ``tool_name -> owner`` across all activated plugins. | INTERNAL |
| `contact` | `def contact(name: str) -> dict[str, Any]` | The plugin's declared support channels (`author`, `co_authors`, `email`, `homepage`, `repository`, `docs`), empty values omitted. | PUBLIC |
| `_installed_ledger_path` | `@staticmethod def _installed_ledger_path() -> str` | Path of the authoritative installed-plugin ledger. | INTERNAL |
| `_load_installed_ledger` | `def _load_installed_ledger() -> dict[str, dict[str, Any]]` | Load ``{name: record}`` from ``installed.json`` (missing -> empty). | INTERNAL |
| `_save_installed_ledger` | `def _save_installed_ledger(records: dict[str, dict[str, Any]]) -> None` | Persist the installed-plugin ledger atomically enough for crash safety. | INTERNAL |
| `record_installed` | `def record_installed(name: str, version: str, *, source: str='user', pkg_dir: str='', sha256: str='') -> None` | Add (or refresh) a plugin's entry in the installed ledger. | PUBLIC |
| `record_uninstalled` | `def record_uninstalled(name: str) -> None` | Drop a plugin's entry from the installed ledger (no-op if absent). | PUBLIC |
| `installed_records` | `def installed_records() -> dict[str, dict[str, Any]]` | Return the raw ``{name: record}`` installed ledger. | PUBLIC |
| `is_plugin_disabled` | `def is_plugin_disabled(name: str) -> bool` | True when the installed ledger marks *name* as disabled. | PUBLIC |
| `set_plugin_enabled` | `def set_plugin_enabled(name: str, enabled: bool) -> bool` | Persist the enabled flag and apply it to the runtime: disable deactivates immediately, enable activates (rolling the flag back if activation fails); always notifies change listeners. | PUBLIC |
| `plugin_auto_activate_enabled` | `def plugin_auto_activate_enabled(name: str) -> bool` | Whether *name* should participate in automatic activation (built-ins always True; non-built-ins require the global `plugin_system_auto_activate()` switch plus manifest eligibility). | PUBLIC |
| `plugin_system_auto_activate` | `def plugin_system_auto_activate() -> bool` | Read the global auto-activation switch from `plugins/state/system.json` (default True). | PUBLIC |
| `set_plugin_system_auto_activate` | `def set_plugin_system_auto_activate(auto: bool) -> bool` | Persist the global auto-activation switch and apply it live (activates enabled eligible plugins or deactivates all non-built-in active plugins), then notify listeners; returns True. | PUBLIC |
| `close_all_transports` | `def close_all_transports() -> None` | Close every active distributed plugin transport. | PUBLIC |
| `reset` | `def reset() -> None` | Deactivate everything and clear all registry state. | PUBLIC |


## Phase 6.1 additions

- `manifest_is_builtin(manifest)` (module-level) is the single predicate for `source=MANDATORY` / `tier="mandatory"`.
- `PluginRegistry.is_builtin(name)` exposes it by plugin name; uninstall/disable/install paths reuse it.
- Built-in policy: `snapshot_states()` forces `hidden: true` and `enabled: true` for built-ins; `is_plugin_disabled()` always returns False; `set_plugin_enabled()` and `unregister()` refuse built-ins and return False without touching the ledger or registry.
- `connector_owner_plugin(kind, name)` resolves the plugin whose manifest embeds a connector of *kind* in `provides_connectors`. Any standard plugin package (e.g. a user plugin with connector content) owns its connector contributions; only product-generated standalone connector packages (tags `connector` + subtype + `generated`) may be updated by the unified connector install pipeline (`plugin_install_connector`). Built-in web search does not contribute a connector — Exa is called inside `encre.search.manager.EncreSearchManager`.
- `snapshot_states()` emits `requires_bins` (external CLIs the plugin drives), `auto_install_bins` (the subset from `bootstrap.installable_bins` that the plugin installs itself on activation) and `bin_status` (`bootstrap.bin_status_map(manifest)`: per-bin `{"installed": bool, "version": str}` from the developer-customisable version probe), so the market renders CLI rows with real version + green/red indicator.
- For plugins declaring `manifest.auth`, `snapshot_states()` also emits `auth` (the declaration) and `auth_status` (`encre.plugins.auth.auth_status(manifest)`, masked live login state cached 60s); plugins without `auth` omit both keys.
- `snapshot_states()` caches package presence against each parent directory's
  `(mtime_ns, size, inode)`, reducing hundreds of plugin probes to one probe per
  install root while still observing external deletions/replacements.

## Plugin-only contributions (sync)

- Holds `_rule_cache` (cleared on activation changes); `snapshot_states()` emits `provides.rules` and `provides.connectors` (canonical connector descriptors for both `im` and `mcp` subtypes, instead of separate `gateways`/`mcp` keys).

## Core hardening (2026-12-27)

- Change notification hardening: `_notify_state_lock` + `_notify_cond` serialize listener dispatch; same-thread re-entrant notifications coalesce into the outer dispatch; notifications from other threads wait for the owner and trigger a trailing round (`_notify_generation`, capped by `_MAX_CHANGE_NOTIFY_ROUNDS`), so listeners never run concurrently and no change is lost. Batch activation (`_activation_batch_depth`/`_activation_batch_dirty` guarded by `_batch_state_lock`) defers notifications until `activate_all` releases `_activate_all_lock`; `_activate_all_lock` and `_activation_tls` are created in `__init__`.

## Performance & coalescing (2026-12-31)

- Removed the duplicate streaming activation pool (`begin_stream_activation` / `finish_stream_activation` and its 8-worker executor). `discover_all(wait=False)` activates built-ins synchronously and starts one background daemon thread (`ea-auto-activate`) that reuses the single `_activate_auto_plugins` wave scheduler; `discover_all(wait=True)` runs that scheduler synchronously.
- `_begin_change_batch` / `_end_change_batch` wrap `activate_all`, `deactivate_all`, `_activate_auto_plugins`, `_discover_all_once`, and `restart_plugins` so one batch emits one change notification.
- `snapshot_states()` prefetches `bin_status_map` and `auth_status` with a bounded thread pool instead of probing serially inside the row loop; `list_plugin_summaries()` serves fast lists without external probes.
- `activate_all` / `deactivate_all` still use one coalesced notify; the Core hardening note above about batch activation remains accurate and now shares the same batch helpers.

<!-- sandbox-cli-grants -->
## Plugin option snapshot

- `_plugin_options_snapshot(name: str) -> dict[str, dict[str, bool]]` — module helper wrapping `plugin_options`; `PluginRegistry.snapshot_states` now includes `"options"` in each state entry so the renderer can seed switch states.
