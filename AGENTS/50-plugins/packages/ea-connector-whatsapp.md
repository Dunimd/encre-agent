# `ea-connector-whatsapp`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_whatsapp.plugin:create_plugin` |
| Module dir | `ea_connector_whatsapp` |
| Source | [ea-connector-whatsapp/](../../../core/ea_tools/ea-connector-whatsapp) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_WhatsAppConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `whatsapp.py`

- PUBLIC classes: `WhatsAppAdapter`
- PUBLIC functions: `check_whatsapp_requirements`, `validate_config`
- INTERNAL symbols: `_resolve_setting`
- Config keys (`PlatformConfig.extra`): `phone_number_id`, `access_token`, `verify_token`, `app_secret`, optional `api_version`, `webhook_host`, `webhook_port`, `dm_policy`, `allow_from`, `reply_prefix`; environment fallbacks `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_API_VERSION`, `WHATSAPP_WEBHOOK_HOST`, `WHATSAPP_WEBHOOK_PORT`, `WHATSAPP_DM_POLICY`, `WHATSAPP_ALLOWED_USERS`, `WHATSAPP_ALLOW_ALL_USERS`, `WHATSAPP_REPLY_PREFIX`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `whatsapp_common.py`

- PUBLIC classes: `WhatsAppBehaviorMixin`
- PUBLIC functions: —
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
