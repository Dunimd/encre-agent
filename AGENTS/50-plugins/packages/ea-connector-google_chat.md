# `ea-connector-google_chat`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_google_chat.plugin:create_plugin` |
| Module dir | `ea_connector_google_chat` |
| Source | [ea-connector-google-chat/](../../../core/ea_tools/ea-connector-google_chat) |

## Files and symbols

The adapter is split into responsibility-focused mixin modules composed by
`adapter.py`:

| Module | Symbol(s) | Responsibility |
|---|---|---|
| `adapter.py` | `GoogleChatAdapter`, `_build_adapter` | Thin composed adapter class + public module exports |
| `common.py` | `check_google_chat_requirements`, `_ThreadCountStore`, `format_message`, `chunk_text`, `resolve_transport_settings` | Shared constants, logger, retry classification, text formatting/chunking, persisted thread counts |
| `auth.py` | `_GoogleChatAuthMixin`, `_CachedGoogleAuthRequest`, `_get_google_id_token_request`, `_verify_google_id_token`, `load_service_account_credentials`, `load_adc_credentials` | Service-account/ADC/user-OAuth clients and ID-token verification |
| `connection.py` | `_GoogleChatConnectionMixin` | Config validation, connect/disconnect, Pub/Sub supervisor with backoff, loop bridge, bot-id resolution |
| `inbound.py` | `_GoogleChatInboundMixin` | Pub/Sub and HTTP event parsing, dedup, `MessageEvent` building, `/setup-files` short-circuit |
| `commands.py` | `_GoogleChatSetupFilesMixin` | In-chat `/setup-files` OAuth consent flow |
| `outbound.py` | `_GoogleChatOutboundMixin` | Text send/edit/delete, typing-card lifecycle, retry, thread routing, `get_chat_info` |
| `cards.py` | `_GoogleChatCardsMixin`, `card_spec_to_cards_v2`, `_required_str`, `_button_to_chat`, `_widget_to_chat` | `cardsV2` conversion, `send_card`, `send_clarify` |
| `media.py` | `_GoogleChatMediaMixin` | Inbound attachment download, outbound native media upload/fallback |
| `setup.py` | `_validate_config`, `_check_for_registry`, `_is_connected`, `_env_enablement`, `interactive_setup`, `_standalone_send`, `_check_requirements` | Registry hooks, setup wizard, standalone REST sender |
| `oauth.py` | `load_user_credentials`, `refresh_or_none`, `build_user_chat_service`, `list_authorized_emails`, `install_deps`, `check_auth`, `store_client_secret`, `get_auth_url`, `exchange_auth_code`, `revoke`, `main` | Per-user OAuth CLI and token helpers |
| `plugin.py` | `create_plugin` (`_GoogleChatConnectorPlugin`) | Plugin entry point |

- `adapter.py` re-exports `GoogleChatAdapter`, `check_google_chat_requirements`, `card_spec_to_cards_v2`, `interactive_setup`, `_build_adapter`, `_check_requirements`, `_validate_config`, `_check_for_registry`, `_is_connected`, `_env_enablement`, `_standalone_send`.
- Config keys (`PlatformConfig.extra`): `project_id`, `subscription_name`, `service_account_json`, `http_events_url`; environment fallbacks `GOOGLE_CHAT_PROJECT_ID`, `GOOGLE_CHAT_SUBSCRIPTION_NAME`, `GOOGLE_CHAT_SERVICE_ACCOUNT_JSON` (then `GOOGLE_APPLICATION_CREDENTIALS`), `GOOGLE_CHAT_HTTP_EVENTS_URL`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
