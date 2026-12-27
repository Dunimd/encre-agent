# `ea-connector-telegram`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_telegram.plugin:create_plugin` |
| Module dir | `ea_connector_telegram` |
| Source | [ea-connector-telegram/](../../../core/ea_tools/ea-connector-telegram) |

## Files and symbols

The adapter is split into responsibility-focused mixin modules composed by
`adapter.py`:

| Module | Symbol(s) | Responsibility |
|---|---|---|
| `adapter.py` | `TelegramAdapter`, `check_telegram_requirements`, `interactive_setup`, `_build_adapter` | Thin composed adapter class + public re-exports |
| `core.py` | `TelegramCoreMixin` | Construction, connect/disconnect, application setup |
| `auth_gating.py` | `TelegramAuthGatingMixin` | DM/group authorization and access policy |
| `polling.py` | `TelegramPollingMixin` | Long-poll loop, recovery, progress verification |
| `inbound.py` | `TelegramInboundMixin` | Message, command, media and callback update handlers |
| `messaging.py` | `TelegramMessagingMixin` | Outbound text delivery and chunking |
| `rich_messages.py` | `TelegramRichMessagesMixin` | Bot API 10.1 rich-message rendering |
| `keyboards_callbacks.py` | `TelegramKeyboardsCallbacksMixin` | Inline keyboards, approval prompts, callback queries |
| `media.py` | `TelegramMediaMixin` | Media upload/download |
| `dm_topics.py` | `TelegramDmTopicsMixin` | Private DM topic routing |
| `common.py` | `check_telegram_requirements`, `_escape_mdv2`, `_strip_mdv2` | Shared constants, redaction and formatting helpers |
| `telegram_ids.py` | `normalize_telegram_chat_id`, `telegram_chat_id_key`, `looks_like_telegram_username`, `parse_telegram_username_target` | Chat-id parsing helpers |
| `telegram_network.py` | `TelegramFallbackTransport`, `parse_fallback_ip_env` | Proxy and DNS-over-HTTPS fallback transport |
| `plugin.py` | `create_plugin` (`_TelegramConnectorPlugin`) | Plugin entry point |

- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
