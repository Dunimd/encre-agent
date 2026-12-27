# `ea-connector-dingtalk`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_dingtalk.plugin:create_plugin` |
| Module dir | `ea_connector_dingtalk` |
| Source | [ea-connector-dingtalk/](../../../core/ea_tools/ea-connector-dingtalk) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `DingTalkAdapter`
- PUBLIC functions: `check_dingtalk_requirements`, `interactive_setup`
- INTERNAL symbols: `_SafeLogFormatFilter`, `_IncomingHandler`, `_install_safe_log_filter`, `_manual_credential_entry`, `_apply_yaml_config`, `_is_connected`, `_build_adapter`, `_check_requirements`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DingTalkConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
