# `ea-connector-photon`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_photon.plugin:create_plugin` |
| Module dir | `ea_connector_photon` |
| Source | [ea-connector-photon/](../../../core/ea_tools/ea-connector-photon) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `PhotonAdapter`
- PUBLIC functions: `check_requirements`, `validate_config`, `is_connected`
- INTERNAL symbols: `_coerce_port`, `_sidecar_runtime_dir`, `_sidecar_state_path`, `_read_sidecar_state`, `_write_sidecar_state`, `_clear_sidecar_state`, `_sync_sidecar_files`, `_declared_sidecar_spec`, `_installed_sidecar_version`, `_parse_version`, `_version_satisfies`, `_sidecar_deps_ready`, `_install_sidecar_deps`, `_resolve_project_credentials`, `_env_enablement`, `_markdown_enabled`, `_attachment_message_type`, `_cache_inbound_attachment`, `_standalone_send`, `_build_adapter`
- Config keys (`PlatformConfig.extra`): `project_id`, `project_secret`, optional `sidecar_port`, `require_mention`, `mention_patterns`; credential precedence `config.extra` -> env store `PHOTON_PROJECT_ID` / `PHOTON_PROJECT_SECRET` -> on-disk auth store.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `auth.py`

- PUBLIC classes: `PhotonDashboardAuthError`, `DeviceCode`
- PUBLIC functions: `load_photon_token`, `store_photon_token`, `load_project_credentials`, `load_dashboard_project_id`, `store_project_credentials`, `store_user_numbers`, `request_device_code`, `poll_for_token`, `validate_photon_token`, `login_device_flow`, `get_session`, `list_projects`, `find_project_by_name`, `create_project`, `regenerate_project_secret`, `list_users`, `find_user_by_phone`, `create_user`, `register_user_if_absent`, `user_assigned_line`, `load_user_numbers`, `refresh_user_numbers`, `list_lines`, `add_line`, `get_imessage_line`
- INTERNAL symbols: `_DeviceTokenCandidate`, `_auth_json_path`, `_load_auth`, `_save_auth`, `_persist_runtime_env`, `_dashboard_host`, `_spectrum_host`, `_bearer`, `_basic`, `_response_error_detail`, `_raise_for_status`, `_device_response_token_candidates`, `_clean_bearer_token`, `_header_value`, `_dashboard_get`, `_validated_dashboard_token`, `_safe`, `_unwrap_list`, `_normalize_phone`, `_spectrum_envelope_error`, `_configured_operator_phone`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_PhotonConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `sidecar/index.mjs`, `sidecar/package.json`

- Node sidecar driving the official `spectrum-ts` SDK; loopback endpoints `POST /healthz`, `GET /inbound` (NDJSON), `POST /send`, `POST /send-attachment`, `POST /edit`, `POST /typing`, `POST /react`, `POST /unreact`, `POST /shutdown`, all authenticated with `X-Encre-Sidecar-Token`.
- `package.json` declares the `spectrum-ts` dependency; both files are copied to `<data dir>/gateway/connectors/photon/sidecar` and installed there on first connect.
