# `ea-connector-irc`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_irc.plugin:create_plugin` |
| Module dir | `ea_connector_irc` |
| Source | [ea-connector-irc/](../../../core/ea_tools/ea-connector-irc) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `IRCAdapter`
- PUBLIC functions: `check_requirements`, `validate_config`, `interactive_setup`, `is_connected`
- INTERNAL symbols: `_parse_irc_message`, `_extract_nick`, `_strip_irc_control_chars`, `_is_safe_irc_token`, `_is_irc_channel`, `_strip_markdown`, `_parse_positive_int`, `_resolve_max_message_length`, `_split_irc_lines`, `_parse_bool_value`, `_parse_allowlist`, `_env_enablement`, `_standalone_send`, `_build_adapter`, `_check_requirements`
- Config keys (`PlatformConfig.extra`): `server`, `port`, `nickname`, `channel`, `server_password`, optional `use_tls`, `nickserv_password`, `allowed_users`, `allow_all_users`; environment fallbacks `IRC_SERVER`, `IRC_PORT`, `IRC_NICKNAME`, `IRC_CHANNEL`, `IRC_SERVER_PASSWORD`, `IRC_USE_TLS`, `IRC_NICKSERV_PASSWORD`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_IRCConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
