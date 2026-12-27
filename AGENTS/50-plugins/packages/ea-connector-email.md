# `ea-connector-email`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_email.plugin:create_plugin` |
| Module dir | `ea_connector_email` |
| Source | [ea-connector-email/](../../../core/ea_tools/ea-connector-email) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `EmailAdapter`
- PUBLIC functions: `check_email_requirements`, `validate_email_config`
- INTERNAL symbols: `_IPv4SMTP`, `_IPv4SMTP_SSL`, `_create_ipv4_connection`, `_smtp_connect`, `_imap_connect`, `_smtp_deliver`, `_build_email_message`, `_send_imap_id`, `_is_automated_sender`, `_as_bool`, `_as_port`, `_resolve_email_settings`, `_dependencies_available`, `_decode_header_value`, `_extract_text_body`, `_strip_html`, `_extract_email_address`, `_domain_of`, `_domains_aligned`, `_verify_sender_authentication`, `_extract_attachments`, `_parse_fetched_message`, `_standalone_send`, `_build_adapter`
- Config keys (`PlatformConfig.extra`): `address`, `password`, `smtp_host`, `smtp_port`, `imap_host`, `imap_port`; environment fallbacks `EMAIL_ADDRESS`, `EMAIL_PASSWORD`, `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_IMAP_HOST`, `EMAIL_IMAP_PORT`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_EmailConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
