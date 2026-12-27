# `ea-connector-weixin`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_weixin.plugin:create_plugin` |
| Module dir | `ea_connector_weixin` |
| Source | [ea-connector-weixin/](../../../core/ea_tools/ea-connector-weixin) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_WeixinConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `weixin.py`

- PUBLIC classes: `ContextTokenStore`, `TypingTicketCache`, `WeixinAdapter`
- PUBLIC functions: `atomic_json_write`, `check_weixin_requirements`, `save_weixin_account`, `load_weixin_account`
- INTERNAL symbols: `_is_stale_session_ret`, `_make_ssl_connector`, `_safe_id`, `_json_dumps`, `_pkcs7_pad`, `_aes128_ecb_encrypt`, `_aes128_ecb_decrypt`, `_aes_padded_size`, `_random_wechat_uin`, `_base_info`, `_headers`, `_account_dir`, `_account_file`, `_cdn_download_url`, `_cdn_upload_url`, `_parse_aes_key`, `_guess_chat_type`, `_assert_weixin_cdn_url`, `_media_reference`, `_mime_from_filename`
- Config keys (`PlatformConfig.extra`): `account_id`, `token`, `base_url`, `cdn_base_url`, `dm_policy`, `group_policy`, `allow_from`, `group_allow_from`; environment fallbacks `WEIXIN_ACCOUNT_ID`, `WEIXIN_TOKEN`, `WEIXIN_BASE_URL`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
