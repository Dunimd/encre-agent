# `ea-connector-line`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_line.plugin:create_plugin` |
| Module dir | `ea_connector_line` |
| Source | [ea-connector-line/](../../../core/ea_tools/ea-connector-line) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `LineAdapter`
- PUBLIC functions: `strip_markdown_preserving_urls`, `split_for_line`, `verify_line_signature`, `check_requirements`, `validate_config`, `is_connected`, `interactive_setup`
- INTERNAL symbols: `_LineApiError`, `_LineClient`, `_resolve_chat`, `_allowed_for_source`, `_extract_error_message`, `_parse_retry_after`, `_classify_status`, `_text_message`, `_image_message`, `_audio_message`, `_video_message`, `_csv_set`, `_config_id_set`, `_truthy_env`, `_env_enablement`, `_standalone_send`, `_build_adapter`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_LineConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
