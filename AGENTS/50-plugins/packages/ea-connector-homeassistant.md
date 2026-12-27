# `ea-connector-homeassistant`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_homeassistant.plugin:create_plugin` |
| Module dir | `ea_connector_homeassistant` |
| Source | [ea-connector-homeassistant/](../../../core/ea_tools/ea-connector-homeassistant) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `HomeAssistantAdapter`
- PUBLIC functions: `check_ha_requirements`, `validate_ha_config`
- INTERNAL symbols: `_as_int`, `_as_bool`, `_as_str_set`, `_resolve_ha_settings`, `_ws_url_for`, `_parse_retry_after`, `_post_persistent_notification`, `_standalone_send`, `_build_adapter`
- Config keys (`PlatformConfig.extra`): `server_url`, `access_token`; environment fallbacks `HASS_URL`, `HASS_TOKEN`; event filters `watch_domains`, `watch_entities`, `ignore_entities`, `watch_all`, `cooldown_seconds`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_HomeAssistantConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
