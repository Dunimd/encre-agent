# `core/encre_agent/protocol/handlers/settings.py`

**Purpose** —No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 2061 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [settings.py](../../../../core/encre_agent/protocol/handlers/settings.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SettingsHandlers` | class | `class SettingsHandlers` | Model, config, MCP, agent and data-management mixin. | PUBLIC |

## Classes

### `SettingsHandlers`

Visibility: **PUBLIC** 路 Model, config, MCP, agent and data-management mixin.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_ping` | `async def _h_ping(ws: Any, msg: ClientPing) -> None` | Heartbeat: bump the current session and reply with a pong. | INTERNAL |
| `_h_list_models` | `async def _h_list_models(ws: Any, msg: ClientListModels) -> None` | Return the model list advertised by the active backend. | INTERNAL |
| `_h_configure` | `async def _h_configure(ws: Any, msg: ClientConfigure) -> None` | Apply a config patch from the frontend, persist, and push. | INTERNAL |
| `_h_wechat_scan` | `async def _h_wechat_scan(ws: Any, msg: ClientWechatScan) -> None` | Request a platform QR code for login and start background polling. | INTERNAL |
| `_h_get_config` | `async def _h_get_config(ws: Any, msg: ClientGetConfig) -> None` | Return the current configuration data and available skills. | INTERNAL |
| `_h_delete_ssh_host` | `async def _h_delete_ssh_host(ws: Any, msg: ClientDeleteSshHost) -> None` | Remove a literal local `~/.ssh/config` Host alias and reply with a fresh config snapshot. | INTERNAL |
| `_h_get_gateway_status` | `async def _h_get_gateway_status(ws: Any, _msg: ClientGetGatewayStatus) -> None` | Reply with the current connector/gateway status snapshot for the requesting socket. | INTERNAL |
| `_h_get_session_files_dir` | `async def _h_get_session_files_dir(ws: Any, msg: ClientGetSessionFilesDir) -> None` | Reply with the absolute per-session files directory for one session. | INTERNAL |
| `_models_updated_payload` | `def _models_updated_payload(info: Any) -> dict[str, Any]` | Build the unified ``models_updated`` payload. | INTERNAL |
| `_send_models_updated` | `async def _send_models_updated(ws: Any, info: Any) -> None` | Emit one ``models_updated`` frame using the unified payload. | INTERNAL |
| `_remember_session_model` | `def _remember_session_model(info: Any, index: int) -> None` | Persist the active model on the session that actually uses it. | INTERNAL |
| `_sync_model_scope` | `def _sync_model_scope(info: Any, index: int) -> None` | Apply a model selection to the storage scope that owns it. | INTERNAL |
| `_propagate_workspace_model` | `def _propagate_workspace_model(info: Any, identity: dict[str, str] \| None, workspace: str) -> None` | Move every resident conversation of *workspace* onto *identity*. | INTERNAL |
| `_h_update_providers` | `async def _h_update_providers(ws: Any, msg: ClientUpdateProviders) -> None` | Replace the provider list, rebuild the backend, and persist. | INTERNAL |
| `_send_context_usage_frame` | `async def _send_context_usage_frame(ws: Any, info: Any) -> None` | Push a fresh ``context_usage`` frame for *info*'s live backend. | INTERNAL |
| `_h_set_active_model` | `async def _h_set_active_model(ws: Any, msg: ClientSetActiveModel) -> None` | Activate a model by index and rebuild the backend. | INTERNAL |
| `_h_delete_model` | `async def _h_delete_model(ws: Any, msg: ClientDeleteModel) -> None` | Delete a model from its owning provider and rebuild the backend. | INTERNAL |
| `_h_fetch_models` | `async def _h_fetch_models(ws: Any, msg: ClientFetchModels) -> None` | Fetch the model catalogue from a provider endpoint. | INTERNAL |
| `_h_validate_model` | `async def _h_validate_model(ws: Any, msg: ClientValidateModel) -> None` | Validate a model endpoint and run only the requested probes: `probe_connectivity` controls the minimal connectivity chat, `probe_context_window` controls live context-window resolution (0 returned when skipped), `probe_reasoning` controls reasoning-level probing, and `capabilities` selects the capability nodes to probe (empty list probes none, `None` keeps full legacy probing). `protocol` is passed to the probe backend. | INTERNAL |
| `_h_list_mode_hooks` | `async def _h_list_mode_hooks(ws: Any, msg: ClientListModeHooks) -> None` | List every hook the settings page manages. | INTERNAL |
| `_hooks_workspace` | `def _hooks_workspace() -> str` | The workspace root the connection's agent is working in, if any. | INTERNAL |
| `_agent_mode_scope` | `def _agent_mode_scope() -> str` | The hook scope the LIVE agent actually runs under. | INTERNAL |
| `_same_path` | `@staticmethod def _same_path(left: str, right: str) -> bool` | True when two paths name the same directory on this platform. | INTERNAL |
| `_workspace_row` | `def _workspace_row(path: str, enabled: bool, hooks: list, current: str, exists: bool=True) -> dict` | One row of the work-mode list: a workspace and what it contributes. | INTERNAL |
| `_workspace_rows` | `def _workspace_rows() -> list` | One row per workspace the app already knows about. | INTERNAL |
| `_hooks_frame` | `def _hooks_frame() -> dict` | The complete ``mode_hooks_list`` payload. | INTERNAL |
| `_agent_hook_system` | `def _agent_hook_system()` |  | INTERNAL |
| `_reload_mode_hooks_now` | `def _reload_mode_hooks_now(scope: str) -> None` | Re-register a flat scope's hooks on the live agent right away. | INTERNAL |
| `_reload_workspace_hooks` | `def _reload_workspace_hooks(edited_workspace: str \| None=None) -> None` | Re-register the open project's hooks -- its bucket and its files. | INTERNAL |
| `_hook_scope_ok` | `def _hook_scope_ok(scope: str) -> bool` |  | INTERNAL |
| `_h_save_mode_hook` | `async def _h_save_mode_hook(ws: Any, msg: ClientSaveModeHook) -> None` | Create or update one flat-scope entry, then hot-reload it. | INTERNAL |
| `_h_delete_mode_hook` | `async def _h_delete_mode_hook(ws: Any, msg: ClientDeleteModeHook) -> None` | Delete one flat-scope entry by id, then hot-reload the scope. | INTERNAL |
| `_h_save_workspace_hook` | `async def _h_save_workspace_hook(ws: Any, msg: ClientSaveWorkspaceHook) -> None` | Create or update one hook inside a single workspace's bucket. | INTERNAL |
| `_h_delete_workspace_hook` | `async def _h_delete_workspace_hook(ws: Any, msg: ClientDeleteWorkspaceHook) -> None` | Delete one hook from a single workspace's bucket by id. | INTERNAL |
| `_h_update_workspace_hooks` | `async def _h_update_workspace_hooks(ws: Any, msg: ClientUpdateWorkspaceHooks) -> None` | Add, enable/disable or remove a whole workspace bucket. | INTERNAL |
| `_h_plugin_config_get` | `async def _h_plugin_config_get(ws: Any, msg: ClientPluginConfigGet) -> None` | Read one plugin-config value from the encrypted config store. | INTERNAL |
| `_h_plugin_config_set` | `async def _h_plugin_config_set(ws: Any, msg: ClientPluginConfigSet) -> None` | Persist one plugin-config value via `config_store.set_plugin_config` and acknowledge to the sender. | INTERNAL |
| `_h_update_agent` | `async def _h_update_agent(ws: Any, msg: ClientUpdateAgent) -> None` | Update the live agent configuration and persist it. | INTERNAL |
| `_h_export_data` | `async def _h_export_data(ws: Any, msg: ClientExportData) -> None` | Export the entire data directory as a plaintext zip archive. | INTERNAL |
| `_h_import_data` | `async def _h_import_data(ws: Any, msg: ClientImportData) -> None` | Import a data archive, re-encrypting with this machine's key. | INTERNAL |
| `_h_agent_list` | `async def _h_agent_list(ws: Any, msg: ClientAgentList) -> None` | Return the configured agent profiles and the active index. | INTERNAL |
| `_h_agent_create` | `async def _h_agent_create(ws: Any, msg: ClientAgentCreate) -> None` | Append a new agent profile and persist the full list. | INTERNAL |
| `_h_agent_delete` | `async def _h_agent_delete(ws: Any, msg: ClientAgentDelete) -> None` | Delete an agent profile by index and persist. | INTERNAL |
| `_h_agent_update` | `async def _h_agent_update(ws: Any, msg: ClientAgentUpdate) -> None` | Update an agent profile in place and persist. | INTERNAL |
| `_h_agent_set_active` | `async def _h_agent_set_active(ws: Any, msg: ClientAgentSetActive) -> None` | Activate an agent profile by index and persist. | INTERNAL |
| `_h_get_usage_stats` | `async def _h_get_usage_stats(ws: Any, msg: ClientGetUsageStats) -> None` | Return aggregated usage statistics for all sessions. | INTERNAL |
| `_build_usage_stats` | `def _build_usage_stats() -> dict[str, Any]` | Aggregate usage stats and resolve model display names. | INTERNAL |

## Config patch routing (`_h_configure`)

The frame is `configure {config: {...}}`; every key is routed by shape, and the write order
below is what makes a patch survive a restart **and** take effect immediately:

1. `network_proxy_*` and `ssh_*` -- written even when empty; an empty value deliberately clears a field. `ssh_hosts` accepts a JSON-object string or a profile object, and the persisted `ssh_*` values are read live by `encre.capabilities.ssh` on the next SSH tool call. The config snapshot additionally exposes read-only `ssh_local_hosts` parsed from local `~/.ssh/config` for the SSH settings panel. `_h_delete_ssh_host` runs `encre.capabilities.ssh_config.ssh_config_remove_host` in a worker thread and then re-sends `config_data`; it is the only path that mutates the local OpenSSH config.
2. `plugin_config/<plugin>/<field>` -- collected into `_plugin_patch` and written through
   `config_store.set_plugin_config` after the main config save.
3. `adapter_*`, `custom_slash_commands`, `keybinds`, `permission_settings` -- special-cased.
4. Anything else must be a field of `EncreConfig`; unknown keys are logged and dropped.
   A `language` patch also fills missing `timezone` / `date_format` / `time_format`
   values from `encre.time_format.locale_time_defaults` (best-fit defaults for
   that locale; explicit values in the same patch win).
   `null` means "unchanged"; an empty string clears text/path/proxy fields. The
   string-list key (`model_pool_cycle_order`) accepts a list or JSON list; the
   `device_permissions` dict accepts an object or JSON object and is normalized
   through `encre.device.permissions.normalize_device_permissions`; invalid
   numeric/list/dict values are rejected before mutation.
   `permission_settings` is reserved for the dedicated partial-map merge, so one policy
   edit cannot replace the whole table.
5. `_default_config` mirrors only accepted `PANEL_SETTING_KEYS`, using the coerced request
   value. Those values are also copied to every resident session (including parked
   workspace pools). Explicit workspace `language` overrides and independently different
   language values are preserved; prompt caches are invalidated after language **or
   device-permission** changes because both feed the cached system prompt (Device Context
   block included).
   The `configured` echo returns canonical/current values so optimistic UI can roll back.
6. `_persist_config(session)` writes the main config to disk. `save_config` merges rather
   than replaces the independent `plugin_config` and `hooks` groups.
7. Plugin settings are flushed individually with `set_plugin_config`.
8. If a proxy or domain-policy key changed, `load_settings()` plus the live domain policy
   are passed to `apply_network_proxy()`, refreshing the standard proxy environment variables.
   A saved `fetch_domain_policy` is also installed process-wide via
   `encre.ssrf.set_fetch_domain_policy()` and pushed to active plugin workers through
   `PluginRegistry.sync_fetch_domain_policy()`.
9. **Only then** `session.agent.rebuild_backend()` runs for backend or proxy keys. HTTP
   clients snapshot proxy configuration at construction, so rebuilding before step 8
   silently kept the old proxy.

`_h_plugin_config_set` uses the same `config_store.set_plugin_config` writer for a direct
`plugin_config_set` request and acknowledges with `plugin_config_saved`.

`_h_update_agent` treats absent fields as unchanged (`None` wire defaults), accepts an
empty system prompt as a clear, and handles `max_turns=0` as unlimited. `sandbox_posture`
is validated up front with `parse_sandbox_posture`; an unknown value returns a
`bad_request` error and applies nothing. Valid values route through
`loop.set_sandbox_posture` (which records the durable `sandbox.posture` event), mirror
into `_default_config` outside a workspace, or into the project override via
`_save_workspace_config` inside one. `_persist_config` keeps project-owned language,
prompt, specialty, permission mode, turn limits and sandbox posture out of the global
config write.

## See also

- [`harness/encre/config_store.md`](../../../20-harness/config_store.md) -- `PANEL_SETTING_KEYS`,
  `set_plugin_config`, independent groups.
- [`handlers/base.md`](base.md) -- `_build_config_data` (`ui_settings` bag), `_persist_config`.
- [`server/app.md`](../../server/app.md) -- startup order: proxy applied before adapters start.

## Custom provider names

`_h_update_providers` detects custom providers with `provider_catalog.is_custom_provider`
(all `*_compatible` protocol entries), requires a non-empty `name`, and checks duplicate
names against both built-in labels and other custom provider names in the same namespace.
