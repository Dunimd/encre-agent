# `ea-connector-sms`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_sms.plugin:create_plugin` |
| Module dir | `ea_connector_sms` |
| Source | [ea-connector-sms/](../../../core/ea_tools/ea-connector-sms) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `SmsAdapter`
- PUBLIC functions: `check_sms_requirements`, `validate_sms_config`
- INTERNAL symbols: `_as_int`, `_resolve_sms_settings`, `_credentials_present`, `_dependencies_available`, `_basic_auth`, `_parse_retry_after`, `_parse_json_body`, `_post_twilio_message`, `_media_extension`, `_standalone_send`, `_build_adapter`
- Config keys (`PlatformConfig.extra`): `account_sid`, `auth_token`, `phone_number`; environment fallbacks `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`; inbound webhook `SMS_WEBHOOK_HOST`, `SMS_WEBHOOK_PORT`, `SMS_WEBHOOK_URL`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SmsConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
