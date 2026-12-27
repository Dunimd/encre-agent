# `ea-connector-raft`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_raft.plugin:create_plugin` |
| Module dir | `ea_connector_raft` |
| Source | [ea-connector-raft/](../../../core/ea_tools/ea-connector-raft) |

## Files and symbols

### `adapter.py`

- PUBLIC classes: `RaftAdapter`
- PUBLIC functions: `check_raft_requirements`, `interactive_setup`
- INTERNAL symbols: `_path_value`, `_has_content_field`, `_wake_delivery_id`, `_is_connected`, `_build_adapter`
- Official API used: Raft external agents via the `raft agent bridge --wake-adapter wake-channel` local wake endpoint; wake hints are content-free and agent replies go through `raft message send` (<https://docs.raft.build/developers/sdk/external-agents/>, <https://docs.raft.build/developers/sdk/external-agents/wake-and-status/>).
- Config keys under `platforms.raft.extra`: `host`, `port`, `path`, `bridge_token`, `profile` (fallback `RAFT_PROFILE`), `expected_agent` (fallback `RAFT_EXPECTED_AGENT_ID`), `runtime_session`, `max_body_bytes`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_RaftConnectorPlugin`
- Connector UI field: `profile` (stored as `PlatformConfig.extra["profile"]`, fallback `RAFT_PROFILE`).
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
