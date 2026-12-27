# `ea-connector-ntfy`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_ntfy.plugin:create_plugin` |
| Module dir | `ea_connector_ntfy` |
| Source | [ea-connector-ntfy/](../../../core/ea_tools/ea-connector-ntfy) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `NtfyAdapter`
- PUBLIC constants: `MAX_MESSAGE_LENGTH`
- PUBLIC functions: `check_requirements`, `validate_config`, `is_connected`
- INTERNAL symbols: `_FatalStreamError`, `_TransientStreamError`, `_as_bool`, `_build_auth_header`, `_split_utf8`, `_retry_after_seconds`, `_resolve_topic`, `_build_adapter`
- Official API used: ntfy publish/subscribe HTTP API — `POST /{topic}` with `Authorization`, `X-Tags`, `X-Markdown` headers (<https://docs.ntfy.sh/publish/>) and `GET /{topic}/json` JSON stream (<https://docs.ntfy.sh/subscribe/api/>).
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_NtfyConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
