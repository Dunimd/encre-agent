# `harness/encre/plugins/activation.py`

**Purpose** — Activation lifecycle collaborator for :class:`PluginRegistry`.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 1764 lines |
| Tag | — |
| `__all__` | — |
| Source | [activation.py](../../../harness/encre/plugins/activation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginActivation` | class | `class PluginActivation` | Mixin: the plugin activation lifecycle for a registry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_UNRESTRICTED_TIERS`, `_event_matches`, `_memo_wrap`, `_GuardedMethodProxy`, `_wrap_callback_value`, `_GuardedHostSurface`, `_wrap_host_for_plugin`, `_wrap_local_plugin_methods`, `_factory_module_available`, `_restore_local_plugin_methods`

## Module constants

| Name | Value |
|---|---|
| `_UNRESTRICTED_TIERS` | `frozenset({"mandatory"})` — tiers that ship with the product and are never gated |
| `_UNRESTRICTED_RESOURCES` | Grant dict (`network`/`network_listen`/`file_read`/`file_write`/`process_spawn`/`environment` = `*` or `**`, clipboard/screen/memory/session/llm/config flags true) pushed for `_UNRESTRICTED_TIERS` |

## Classes

### `PluginActivation`

Visibility: **PUBLIC** · Mixin: the plugin activation lifecycle for a registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `pending_plugins` | `def pending_plugins() -> list[dict[str, Any]]` | Legacy compatibility shell: return plugins in Python-level PENDING state (normal discovery no longer creates PENDING entries). | PUBLIC |
| `confirm_activation` | `def confirm_activation(name: str, host: dict[str, Any] \| None=None) -> bool` | Import and activate a pending third-party plugin after approval. | PUBLIC |
| `deny_activation` | `def deny_activation(name: str) -> bool` | Drop a pending third-party plugin without ever importing its code. | PUBLIC |
| `_push_tool_danger_levels` | `def _push_tool_danger_levels(manifest: Any) -> None` | Push the plugin's declared per-tool danger levels into the Rust | INTERNAL |
| `_push_plugin_resources` | `def _push_plugin_resources(manifest: Any) -> None` | Push the plugin's manifest-declared resource grants into the Rust engine. Plugins in `_UNRESTRICTED_TIERS` (`mandatory`, i.e. the built-ins that ship with the product) receive `_UNRESTRICTED_RESOURCES` instead, because the engine is fail-closed and they must not be gated; everyone else gets `manifest.resources_payload()`. | INTERNAL |
| `_push_plugin_ui` | `def _push_plugin_ui(manifest: Any) -> None` | Push the plugin's frontend surface grants into the engine. | INTERNAL |
| `_remove_plugin_ui` | `def _remove_plugin_ui(name: str) -> None` |  | INTERNAL |
| `_remove_plugin_resources` | `def _remove_plugin_resources(name: str) -> None` |  | INTERNAL |
| `_dependency_problem` | `def _dependency_problem(manifest: Any) -> str` | Return a blocking reason for an unsatisfied hard dependency. | INTERNAL |
| `_active_dependents` | `def _active_dependents(name: str) -> list[str]` | Active plugins whose hard dependency is *name*. | INTERNAL |
| `activate` | `def activate(name: str, host: dict[str, Any] \| None=None) -> bool` | Activate a registered plugin, invoking its ``on_activate`` hook; any attempted activation (success or failure) notifies change listeners so the ``failed`` state reaches every surface. | PUBLIC |
| `sync_fetch_domain_policy` | `def sync_fetch_domain_policy(policy: Any) -> None` | Push a changed fetch domain policy to every running process transport (in-process plugins share the host `encre.ssrf` global). | PUBLIC |
| `_activate_locked` | `def _activate_locked(name: str, host: dict[str, Any] \| None) -> bool` | Activation body, serialised per plugin by :meth:`activate`. | INTERNAL |

Every refusal inside `_activate_locked` records an actionable reason in
`_failed` — unknown name, pending confirmation, malformed dependency,
transport failure.  Callers such as `manage(plugin_install)` read it through
`list_failed()`, so an install never returns a bare `activation failed`
without saying which condition blocked it.

## Activation preference & enabled separation

- Default policy: all discovered plugins auto-activate with no confirmation
  prompt. `_activate_all_locked` and `_activate_auto_plugins` admit every
  plugin where `is_builtin(name)` or `plugin_auto_activate_enabled(name)`.
- `plugin_auto_activate_enabled(name)`: built-ins always `True`; otherwise the
  global `plugin_system_auto_activate()` switch (default `True`) must be on,
  and manifest `activation="manual"` / `activation_events` still opt out.
- `plugin_system_auto_activate()` / `set_plugin_system_auto_activate(auto)`:
  the single global switch (stored in `plugins/state/system.json`) applied
  live — off deactivates every active non-built-in plugin, on activates every
  enabled eligible plugin. There is no per-plugin activation preference.
- `is_plugin_disabled(name)` (the `enabled` ledger flag) is the user-facing
  on/off switch: disabled plugins are refused by `_activate_locked`, excluded
  from `_activate_all_locked` / `_activate_auto_plugins`, and skipped by lazy
  event activation. `set_plugin_enabled(False)` deactivates immediately;
  `set_plugin_enabled(True)` activates and rolls the switch back if activation
  fails. The auto-activation preference never re-enables a disabled plugin.
- Manifest `auto_activate=False` / `activation="manual"` / `activation_events`
  opt-outs remain separate from `enabled`: an enabled plugin may still stay
  dormant until its event or an explicit activation.
- `activate_all` activates every candidate allowed by the auto-activation
  preference; `deactivate` / `deactivate_all` remain the explicit teardown
  paths.
| `_materialize_ui_spec` | `def _materialize_ui_spec(manifest: Any, kind: str, spec: dict[str, Any], name: str) -> dict[str, Any] \| None` | Resolve file-backed UI specs into the inline shape the wire uses. | INTERNAL |
| `_register_manifest_contributions` | `def _register_manifest_contributions(name: str, manifest: Any, host: dict[str, Any] \| None) -> None` | Register declarative ``contributes`` entries from a manifest. | INTERNAL |
| `_invalidate_cache` | `def _invalidate_cache() -> None` | Clear aggregated caches so the next call rebuilds them. | INTERNAL |
| `_record_undo` | `def _record_undo(plugin_name: str, undo: Any) -> None` | Push a plugin side-effect undo onto its LIFO rollback stack. | INTERNAL |
| `deactivate` | `def deactivate(name: str) -> bool` | Deactivate a plugin: LIFO-undo side effects, cascade to active dependents, then its hook; notifies change listeners. | PUBLIC |
| `emit_activation_event` | `def emit_activation_event(event: str, host: dict[str, Any] \| None=None) -> list[str]` | Fire an activation event; lazily load+activate matching plugins. | PUBLIC |
| `activate_all` | `def activate_all(host: dict[str, Any] \| None=None) -> dict[str, bool]` | Activate every registered plugin under one process-wide serialization lock; return per-name success flags. | PUBLIC |
| `_activation_waves` | `def _activation_waves(names: list[str]) -> list[list[str]]` | Group candidate plugin *names* into dependency-safe waves. | INTERNAL |
| `_run_activation_wave` | `def _run_activation_wave(wave: list[str], host: dict[str, Any] \| None) -> dict[str, bool]` | Activate every plugin in *wave* concurrently in daemon threads, each bounded by `guard.plugin_operation_timeout()` (default 180s, `ENCRE_PLUGIN_OP_TIMEOUT` override); a timed-out plugin is marked FAILED and abandoned so the process-wide activation lock is never held forever. | INTERNAL |
| `deactivate_all` | `def deactivate_all() -> None` | Deactivate all currently active plugins under one coalesced change batch. | PUBLIC |
| `_forget_plugin` | `def _forget_plugin(name: str, *, invalidate_discovery: bool) -> bool` | Drop one plugin's registration, manifest, state, failure, undo stack, lazy flag and declarative contributions; optionally invalidate its discovery-cache entry. | INTERNAL |
| `reload_plugin` | `def reload_plugin(name: str) -> bool` | Deactivate and forget one plugin so a later re-discovery picks up new code; delegates to `_forget_plugin(invalidate_discovery=True)`. | PUBLIC |
| `restart_plugins` | `def restart_plugins(host: dict[str, Any] \| None=None) -> dict[str, Any]` | Rebuild the live plugin set in one coalesced pass: deactivate all, forget non-builtin registrations, re-discover + auto-activate, restore previously active manual plugins, clear failed retries; returns `rediscovered/active_total/restored_manual/failed`. | PUBLIC |

## Core hardening (2026-12-27)

- `activate_all` returns immediately for already-ACTIVATED plugins (`_activate_all_locked` no longer spawns confirmation wave threads for them), and wraps the pass in the shared change batch; `restart_plugins` is the canonical full rebuild used by `manage(plugin_restart)`.
- `_GuardedMethodProxy` / `_GuardedHostSurface` are non-mutating closure-backed proxy instances created by `_make_guarded_method_proxy` / `_make_guarded_host_surface`; they expose no `_target`/`_lt`/`_memo` attributes, wrap **every** callable attribute (not only `execute`/`provide`), preserve `isinstance` via target `__class__`, and map removal callbacks (`off*`/`unregister*`/`unsubscribe*`/`remove*`) to their registered wrapper. `_wrap_host_for_plugin` always returns these host proxies for non-callable/non-factory host values.
- `activate_all` runs each dependency wave in daemon workers under a hard timeout; late callbacks after a timeout are rolled back via `_rollback_timed_out_activation` (deactivate if already ACTIVATED, force FAILED `activation timed out`, invalidate caches) and the wave worker records `box["cancelled"]` so late completion cannot overwrite FAILED. Wave workers carry a per-registry TLS `is_wave_worker` marker; re-entrant `activate_all()` from a worker returns `{}` instead of deadlocking. `_snapshot_plugin_names` retries concurrent dict mutation; `_activation_waves` filters unregistered manifests.

<!-- sandbox-cli-grants -->
## Resource option filtering

- `_push_plugin_resources` filters the manifest's `resources` through `filter_resource_grants(name, manifest.resources)` before pushing grants to the Rust engine for non-trusted plugins, so disabled resource switches never reach the worker sandbox.
- `_schedule_requirement_bootstrap` also fires for manifests declaring `auth` or carrying package third-party dependency manifests (Python/Node/Rust): after `bootstrap.ensure_plugin_requirements`, it calls `encre.plugins.package_deps.install_package_dependencies(pkg_dir, name)` to install missing declared dependencies off the activation path, and calls `encre.plugins.auth.materialize_stored_auth(manifest)` to rewrite the saved credential copy into the CLI profile; change listeners are notified when errors are reported or dependencies were installed.
