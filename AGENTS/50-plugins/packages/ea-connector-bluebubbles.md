# `ea-connector-bluebubbles`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_bluebubbles.plugin:create_plugin` |
| Module dir | `ea_connector_bluebubbles` |
| Source | [ea-connector-bluebubbles/](../../../core/ea_tools/ea-connector-bluebubbles) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `BlueBubblesAdapter`
- PUBLIC functions: `check_bluebubbles_requirements`, `validate_config`
- INTERNAL symbols: `_redact`, `_normalize_server_url`
- Official API used: BlueBubbles REST API (`GET /api/v1/ping`, `GET /api/v1/server/info`, `GET|POST /api/v1/webhook`, `DELETE /api/v1/webhook/{id}`, `POST /api/v1/chat/query`, `POST /api/v1/chat/new`, `POST /api/v1/message/text`, `POST /api/v1/message/attachment`, `GET /api/v1/chat/{guid}?with=participants`, `POST|DELETE /api/v1/chat/{guid}/typing`, `POST /api/v1/chat/{guid}/read`, `GET /api/v1/attachment/{guid}/download`; auth via `password` query parameter) and inbound webhook events (`new-message`, `updated-message`, payload `{"type": ..., "data": {...}}`).
- Config keys (`PlatformConfig.extra`): `server_url`, `password`, `webhook_host`, `webhook_port`, `webhook_path`, `send_read_receipts`, `require_mention`, `mention_patterns`; environment fallbacks `BLUEBUBBLES_SERVER_URL`, `BLUEBUBBLES_PASSWORD`, `BLUEBUBBLES_WEBHOOK_*`, `BLUEBUBBLES_REQUIRE_MENTION`, `BLUEBUBBLES_MENTION_PATTERNS`.
- `SUPPORTS_MESSAGE_EDITING = False`; inbound messages are de-duplicated by GUID across `new-message` / `updated-message`; tapbacks (2000-2005 / 3000-3005, int or numeric string) are filtered; webhook auth uses constant-time comparison.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_BlueBubblesConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
