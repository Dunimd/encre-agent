# `ea-connector-teams`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_teams.plugin:create_plugin` |
| Module dir | `ea_connector_teams` |
| Source | [ea-connector-teams/](../../../core/ea_tools/ea-connector-teams) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `TeamsAdapter`
- PUBLIC functions: `check_requirements`, `validate_config`, `is_connected`, `interactive_setup`
- INTERNAL symbols: `_coerce_port`, `_env_enablement`, `_validate_teams_service_url`, `_standalone_send`, `_build_adapter`
- Config keys (`PlatformConfig.extra`): `client_id`, `client_secret`, `tenant_id`, optional `port`, `service_url`; environment fallbacks `TEAMS_CLIENT_ID`, `TEAMS_CLIENT_SECRET`, `TEAMS_TENANT_ID`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `bridge_server.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_AiohttpBridgeAdapter`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `inbound.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_TeamsInboundMixin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `outbound.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_TeamsOutboundMixin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `summary.py`

- PUBLIC classes: `TeamsSummaryWriter`
- PUBLIC functions: —
- INTERNAL symbols: `_parse_bool`, `_StaticAccessTokenProvider`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_TeamsConnectorPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
