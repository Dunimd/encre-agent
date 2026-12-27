# `ea-connector-wecom`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_wecom.plugin:create_plugin` |
| Module dir | `ea_connector_wecom` |
| Source | [ea-connector-wecom/](../../../core/ea_tools/ea-connector-wecom) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `WeComAdapter`
- PUBLIC functions: `env_float`, `check_wecom_requirements`, `qr_scan_for_bot_info`, `interactive_setup`
- INTERNAL symbols: `_atomic_write`, `_coerce_list`, `_normalize_entry`, `_entry_matches`, `_is_connected`, `_callback_is_connected`, `_build_adapter`, `_build_callback_adapter`, `_check_requirements`
- Config keys (`PlatformConfig.extra`): `bot_id`, `secret`, `websocket_url`, `dm_policy`, `group_policy`, `allow_from`, `group_allow_from`, `groups`; environment fallbacks `WECOM_BOT_ID`, `WECOM_SECRET`, `WECOM_WEBSOCKET_URL`, `WECOM_ALLOWED_USERS`; callback mode uses `corp_id`, `corp_secret`, `agent_id`, `token`, `encoding_aes_key`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `callback_adapter.py`

- PUBLIC classes: `WecomCallbackAdapter`
- PUBLIC functions: `check_wecom_callback_requirements`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_WeComConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `wecom_crypto.py`

- PUBLIC classes: `WeComCryptoError`, `SignatureError`, `DecryptError`, `EncryptError`, `PKCS7Encoder`, `WXBizMsgCrypt`
- PUBLIC functions: —
- INTERNAL symbols: `_sha1_signature`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
