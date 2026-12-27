# `ea-connector-simplex`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_simplex.plugin:create_plugin` |
| Module dir | `ea_connector_simplex` |
| Source | [ea-connector-simplex/](../../../core/ea_tools/ea-connector-simplex) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `SimplexAdapter`
- PUBLIC functions: `check_requirements`, `validate_config`, `is_connected`, `interactive_setup`
- INTERNAL symbols: `_parse_comma_list`, `_redact_id`, `_send_command_for`, `_is_image_ext`, `_is_audio_ext`, `_resolve_ws_url`, `_build_adapter`, `_standalone_send`
- Official API used: simplex-chat CLI WebSocket API — client frames `{"corrId": ..., "cmd": "..."}`; inbound response frames `{"resp": {...}}` (`newChatItems`, `contactRequest`, `rcvFileDescrReady`, `rcvFileComplete`, `chatCmdError`); commands `/_send @<id> json [...]` / `/_send #<id> json [...]` with `msgContent`, `filePath`/`fileSource` and `quotedItemId` replies, `/accept <contactRequestId>`, `/freceive <fileId>`.
- Config keys (`PlatformConfig.extra`): `ws_url` (default `ws://127.0.0.1:5225`), `auto_accept`, `group_allowed`, `allowed_users`, `allow_all_users`; environment fallbacks `SIMPLEX_WS_URL`, `SIMPLEX_AUTO_ACCEPT`, `SIMPLEX_GROUP_ALLOWED`, `SIMPLEX_ALLOWED_USERS`, `SIMPLEX_ALLOW_ALL_USERS`, `ENCRE_SIMPLEX_TEXT_BATCH_DELAY`.
- `SimplexAdapter.SUPPORTS_MESSAGE_EDITING = False` (no CLI edit command; streaming replies are sent once). Direct chats are allowlisted via `allowed_users`/`SIMPLEX_ALLOW_ALL_USERS`; groups via `group_allowed`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SimplexConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
