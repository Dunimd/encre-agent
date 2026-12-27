# `ea-connector-matrix`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_matrix.plugin:create_plugin` |
| Module dir | `ea_connector_matrix` |
| Source | [ea-connector-matrix/](../../../core/ea_tools/ea-connector-matrix) |

## Files and symbols

The adapter is split into responsibility-focused mixin modules composed by
`adapter.py`:

| Module | Symbol(s) | Responsibility |
|---|---|---|
| `adapter.py` | `MatrixAdapter`, `MatrixRoomIdentity`, `check_matrix_requirements`, `interactive_setup` | Thin composed adapter class + public re-exports |
| `common.py` | `get_matrix_capabilities`, `_resolve_max_message_length`, `_create_matrix_session` | Shared constants and helpers |
| `configuration.py` | `_MatrixConfigurationMixin` | Config parsing and option resolution |
| `connection.py` | `_MatrixConnectionMixin`, `_MatrixSyncStore` | Client lifecycle and `/sync` loop |
| `crypto.py` | `_MatrixCryptoMixin`, `_CryptoStateStore`, `_resolve_e2ee_mode` | E2EE key setup, cross-signing and recovery keys |
| `gating.py` | `_MatrixGatingMixin` | DM/room authorization and mention policy |
| `inbound.py` | `_MatrixInboundMixin` | Sync event normalization and `MessageEvent` creation |
| `outbound.py` | `_MatrixOutboundMixin` | Text and media delivery |
| `media.py` | `_MatrixMediaMixin` | Attachment download/upload and encryption |
| `reactions.py` | `_MatrixReactionMixin` | Reaction send/receive |
| `interactions.py` | `_MatrixInteractionMixin`, picker prompts | Approval and selection prompts |
| `rendering.py` | `_MatrixRenderingMixin`, `_sanitize_matrix_html`, `format_message` | Markdown to Matrix HTML and mentions |
| `rooms.py` | `_MatrixRoomMixin`, `MatrixRoomIdentity` | Room creation, invites and identity lookup |
| `setup.py` | `check_matrix_requirements`, `_standalone_send`, `interactive_setup` | Setup hooks and standalone REST delivery |
| `plugin.py` | `create_plugin` (`_MatrixConnectorPlugin`) | Plugin entry point |

- Config keys (`PlatformConfig.extra`): `homeserver`, `token`, optional `user_id`, `password`, `refresh_token`, `device_id`, `e2ee_mode` (`off|optional|required`); environment fallbacks `MATRIX_HOMESERVER`, `MATRIX_ACCESS_TOKEN` / `MATRIX_PASSWORD`, `MATRIX_E2EE_MODE`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
