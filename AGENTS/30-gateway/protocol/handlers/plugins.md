# `core/encre_agent/protocol/handlers/plugins.py`

**Purpose** — Plugin lifecycle handlers: install, uninstall, enable and disable.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 805 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [plugins.py](../../../../core/encre_agent/protocol/handlers/plugins.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginHandlers` | class | `class PluginHandlers` | Plugin install/uninstall handlers. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_log_resync_failure`, `_user_plugins_dir`, `_plugin_project_dirs`, `_find_plugin_dir`, `_MAX_PLUGIN_README_BYTES`, `_read_plugin_readme`, `_read_wheel_module_readme`, `_read_catalog_readme`

## Module constants

| Name | Value |
|---|---|
| `_MAX_PLUGIN_README_BYTES` | `256 * 1024` |

## Classes

### `PluginHandlers`

Visibility: **PUBLIC** · Plugin install/uninstall handlers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_plugin_install` | `async def _h_plugin_install(ws: Any, msg: ClientPluginInstall) -> None` | Install an uploaded archive as a plugin package. | INTERNAL |
| `_h_market_install` | `async def _h_market_install(ws: Any, msg: ClientMarketInstall) -> None` | Install a catalogue plugin by name (market one-click install). | INTERNAL |
| `_install_from_central_index` | `async def _install_from_central_index(registry: Any, name: str, version: str='') -> Any` | Install a central-repository plugin and return its manifest. | INTERNAL |
| `_h_plugin_uninstall` | `async def _h_plugin_uninstall(ws: Any, msg: ClientPluginUninstall) -> None` | Uninstall a plugin by name, removing both its registry entry and files. | INTERNAL |
| `_h_get_plugin_readme` | `async def _h_get_plugin_readme(ws: Any, msg: ClientGetPluginReadme) -> None` | Reply with a plugin package's own README text. | INTERNAL |
| `_schedule_agent_resync` | `def _schedule_agent_resync(mcp_changed: bool=False) -> None` | Run `_resync_agent_plugins` as a background task so the lifecycle reply is not held up. | INTERNAL |
| `_resync_agent_plugins` | `async def _resync_agent_plugins(mcp_changed: bool=False) -> None` | Push the current plugin activation set into the live agent. | INTERNAL |
| `_h_plugin_enable` | `async def _h_plugin_enable(ws: Any, msg: ClientPluginEnable) -> None` | Enable an installed plugin and activate it live; on activation failure rolls `enabled` back and replies `plugin_enable_error` with the reason. | INTERNAL |
| `_h_plugin_disable` | `async def _h_plugin_disable(ws: Any, msg: ClientPluginDisable) -> None` | Disable an installed plugin and deactivate it immediately (persisted across restarts). | INTERNAL |
| `_h_plugin_system_get_settings` | `async def _h_plugin_system_get_settings(ws: Any, _msg: ClientPluginSystemGetSettings) -> None` | Reply with the global plugin-system settings (`plugin_system_settings`). | INTERNAL |
| `_h_plugin_system_set_auto_activate` | `async def _h_plugin_system_set_auto_activate(ws: Any, msg: ClientPluginSystemSetAutoActivate) -> None` | Set the global auto-activation switch and apply it live (activates/deactivates all eligible plugins, built-ins excepted); replies `plugin_system_settings` / `plugin_system_settings_error`. | INTERNAL |
| `_h_plugin_install_connector` | `async def _h_plugin_install_connector(ws: Any, msg: ClientPluginInstallConnector) -> None` | Install an IM/MCP connector *as a plugin* through the unified pipeline (`connector_kind` selects the subtype). | INTERNAL |
| `_h_plugin_install_agent` | `async def _h_plugin_install_agent(ws: Any, msg: ClientPluginInstallAgent) -> None` | Install a sub-agent *as a plugin* through the unified pipeline. | INTERNAL |

## Behaviour notes

- `_h_plugin_install` routes by archive shape: a wheel with one `ea.plugins` entry
  (`_install_wheel_package`), a zip with a root `pyproject.toml` + `ea.plugins` entry point
  (`_install_ea_package_zip`), a plain skill zip (`_install_skill_zip`), or a legacy
  `encre-plugin.json` zip (`_convert_legacy_zip`). All end as standard EA Python packages;
  re-uploading an existing plugin identity unregisters the stale registration before
  discovery.
- Upload decoding/extraction, registry rediscovery, central-index lookup/download and
  directory removal run through `asyncio.to_thread()` / `adiscover_all()` so the event loop
  stays responsive. README and uninstall resolution prefer the manifest's known `pkg_dir`.
- Every lifecycle handler mutates the registry first, then calls `_schedule_agent_resync`
  (fire-and-forget), then broadcasts the new state and only afterwards replies. The resync
  re-runs `reload_plugins()` over every package and reconnects MCP servers, which costs
  seconds; awaiting it before the reply made the client sit on its progress bar until the
  acknowledgement finally arrived. The registry already holds the new state, so the reply and
  the broadcast never need to wait for the agent to catch up.
- `_h_plugin_install_connector` / `_h_plugin_install_agent` both delegate to
  `encre.plugins.packaging` (`connector_spec` / `agent_spec` + `install_package`); the generated
  standard Python package under `<data_dir>/plugins/` is the only install target, so the
  config list is not written.
- Built-in guards: `_h_plugin_enable` / `_h_plugin_disable` reject names where
  `registry.is_builtin(name)` is true (built-ins are always active).
- Enable/disable vs. auto-activate: `_h_plugin_enable` / `_h_plugin_disable`
  flip the ledger `enabled` switch and apply it live (activate/deactivate);
  `_h_plugin_system_set_auto_activate` controls the global auto-activation
  switch for all non-built-in plugins and never overrides a disabled plugin.
- Connector ownership guard: `_h_plugin_install_connector` validates
  `connector_kind` (`im` / `mcp`) and rejects a name whose
  `registry.connector_owner_plugin(kind, name)` is a non-generated standard plugin
  package — a connector embedded in a user plugin belongs to that plugin and
  is not turned into a second standalone connector plugin. `connector_spec`
  additionally rejects invalid payloads and internal built-in MCP names
  (`exa`, used inside `web_search`). Replies `plugin_installed_connector`
  (`connector_kind`, `name`) or `plugin_install_connector_error`.

<!-- sandbox-cli-grants -->
## `_h_plugin_configure`

- `async def _h_plugin_configure(self, ws: Any, msg: ClientPluginConfigure) -> None` — calls `set_option_enabled(msg.name, msg.kind, msg.key, msg.enabled)`; `ValueError` replies with `plugin_config_error` (`message=str(exc)`), other errors are logged.
- When a `resource` or `surface` switch actually changes and the plugin is currently activated (`registry.list_activated()`), the handler restarts it off-loop (`deactivate` then `activate`) so process workers rebuild their OS sandbox with the new effective grants and the engine ownership/grants are re-pushed. In-process guards read the options live on every call.
