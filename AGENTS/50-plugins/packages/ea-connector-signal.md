# `ea-connector-signal`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_signal.plugin:create_plugin` |
| Module dir | `ea_connector_signal` |
| Source | [ea-connector-signal/](../../../core/ea_tools/ea-connector-signal) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `SignalAdapter`
- PUBLIC constants: `MAX_MESSAGE_LENGTH`, `SIGNAL_MAX_ATTACHMENT_SIZE`
- PUBLIC functions: `check_signal_requirements`, `validate_signal_config`
- INTERNAL symbols: `_parse_comma_list`, `_guess_extension`, `_is_image_ext`, `_is_audio_ext`, `_ext_to_mime`, `_remux_aac_to_m4a`, `_render_mentions`, `_is_signal_service_id`, `_looks_like_e164_number`
- Official API used: `signal-cli daemon --http` — `GET /api/v1/check`, SSE `GET /api/v1/events?account=...` (`id:` / `event: receive` / `data:`, `Last-Event-ID` resume, `:` keepalive), JSON-RPC `POST /api/v1/rpc` methods `send` (with `textStyle`/`textStyles`, `attachments`, `quoteTimestamp`/`quoteAuthor`/`quoteMessage`, `editTimestamp`), `sendTyping`, `sendReaction`, `getAttachment` (`recipient` or `groupId` required), `listContacts`.
- Config keys (`PlatformConfig.extra`): `account`, `http_url`, `ignore_stories`, `ignore_attachments`, `require_mention`; environment fallbacks `SIGNAL_HTTP_URL`, `SIGNAL_ACCOUNT`, `SIGNAL_ALLOWED_USERS`, `SIGNAL_GROUP_ALLOWED_USERS`, `SIGNAL_REQUIRE_MENTION`, `SIGNAL_REACTIONS`.
- `SignalAdapter.SUPPORTS_MESSAGE_EDITING = True`; `send()` returns the delivered timestamp as `message_id` and `edit_message()` re-sends with `editTimestamp`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SignalConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `signal_format.py`

- PUBLIC classes: —
- PUBLIC functions: `markdown_to_signal`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `signal_rate_limit.py`

- PUBLIC classes: `SignalRateLimitError`, `SignalSchedulerError`, `SignalAttachmentScheduler`
- PUBLIC functions: `get_scheduler`
- INTERNAL symbols: `_extract_retry_after_seconds`, `_is_signal_rate_limit_error`, `_format_wait`, `_signal_send_timeout`, `_reset_scheduler`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
