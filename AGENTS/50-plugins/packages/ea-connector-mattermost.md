# `ea-connector-mattermost`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_mattermost.plugin:create_plugin` |
| Module dir | `ea_connector_mattermost` |
| Source | [ea-connector-mattermost/](../../../core/ea_tools/ea-connector-mattermost) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `MattermostAdapter`
- PUBLIC functions: `check_mattermost_requirements`, `validate_mattermost_config`, `interactive_setup`
- INTERNAL symbols: `_MattermostApiError`, `_MattermostWsAuthError`, `_extract_mattermost_error`, `_classify_http_status`, `_header_float`, `_parse_retry_after_headers`, `_api_error_from_response`, `_send_result_from_error`, `_standalone_send`, `_apply_yaml_config`, `_is_connected`, `_build_adapter`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_MattermostConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
