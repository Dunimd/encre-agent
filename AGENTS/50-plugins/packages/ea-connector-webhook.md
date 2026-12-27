# `ea-connector-webhook`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_webhook.plugin:create_plugin` |
| Module dir | `ea_connector_webhook` |
| Source | [ea-connector-webhook/](../../../core/ea_tools/ea-connector-webhook) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `WebhookAdapter`
- PUBLIC functions: `check_webhook_requirements`
- INTERNAL symbols: `_is_loopback_host`, `_hmac_str_equal`
- Signature schemes: GitHub `X-Hub-Signature-256`, GitLab `X-Gitlab-Token`, Svix headers, Standard Webhooks headers, generic `X-Webhook-Signature-V2`/`X-Webhook-Timestamp`, legacy `X-Webhook-Signature`. Config keys under `platforms.webhook.extra`: `host`, `port`, `listen_path` (default `/webhooks`), `secret`, `routes`, `rate_limit`, `max_body_bytes`, `script_timeout_seconds`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_WebhookConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `webhook_filters.py`

- PUBLIC classes: `WebhookRouteProcessor`
- PUBLIC functions: —
- INTERNAL symbols: `_stringify_filter_value`, `_resolve_profile_path`, `_resolve_script_path`, `_load_filter_file_values`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
