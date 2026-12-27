# `ea-connector-qqbot`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_qqbot.plugin:create_plugin` |
| Module dir | `ea_connector_qqbot` |
| Source | [ea-connector-qqbot/](../../../core/ea_tools/ea-connector-qqbot) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `QQCloseError`, `QQAdapter`
- PUBLIC functions: `check_qq_requirements`
- INTERNAL symbols: `_coerce_list`, `_cache_image_from_bytes`, `_cache_document_from_bytes`, `_validate_qq_config`
- Config keys (`PlatformConfig.extra`): `app_id`, `client_secret`, `allow_from`, `group_allow_from`, `dm_policy`, `group_policy`, `stt` (`provider`, `base_url`, `api_key`, `model`); environment fallbacks `QQ_APP_ID`, `QQ_CLIENT_SECRET`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `chunked_upload.py`

- PUBLIC classes: `UploadDailyLimitExceededError`, `UploadFileTooLargeError`, `ChunkedUploader`
- PUBLIC functions: `format_size`
- INTERNAL symbols: `_UploadProgress`, `_PreparePart`, `_PrepareResult`, `_parse_prepare_response`, `_read_file_chunk`, `_compute_file_hashes`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `crypto.py`

- PUBLIC classes: —
- PUBLIC functions: `generate_bind_key`, `decrypt_secret`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `keyboards.py`

- PUBLIC classes: `KeyboardButtonPermission`, `KeyboardButtonAction`, `KeyboardButtonRenderData`, `KeyboardButton`, `KeyboardRow`, `KeyboardContent`, `InlineKeyboard`, `ApprovalRequest`, `ApprovalSender`, `InteractionEvent`
- PUBLIC functions: `parse_approval_button_data`, `parse_update_prompt_button_data`, `build_approval_keyboard`, `build_update_prompt_keyboard`, `build_approval_text`, `parse_interaction_event`
- INTERNAL symbols: `_make_callback_button`, `_build_exec_text`, `_build_plugin_text`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `onboard.py`

- PUBLIC classes: `BindStatus`
- PUBLIC functions: `build_connect_url`, `qr_register`
- INTERNAL symbols: `_render_qr`, `_create_bind_task`, `_poll_bind_result`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_QQConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `utils.py`

- PUBLIC classes: —
- PUBLIC functions: `build_user_agent`, `get_api_headers`, `coerce_list`
- INTERNAL symbols: `_get_encre_version`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
