# `ea-connector-discord`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_discord.plugin:create_plugin` |
| Module dir | `ea_connector_discord` |
| Source | [ea-connector-discord/](../../../core/ea_tools/ea-connector-discord) |

## Files and symbols

The adapter is split into responsibility-focused mixin modules composed by
`adapter.py`:

| Module | Symbol(s) | Responsibility |
|---|---|---|
| `adapter.py` | `DiscordAdapter`, `check_discord_requirements`, `interactive_setup`, `_build_adapter` | Thin composed adapter class + public re-exports |
| `_common.py` | shared helpers, `atomic_json_write`, `is_safe_url`, `_build_allowed_mentions` | Constants, HTTP safety and small utilities |
| `_gateway.py` | gateway lifecycle mixin | Discord client setup, reconnect and ready handling |
| `_inbound.py` | inbound mixin | Message/thread history ingestion and `MessageEvent` creation |
| `_outbound.py` | outbound mixin | Text and media delivery, chunking |
| `_gating.py` | gating mixin | DM/group authorization and mention policy |
| `_interactions.py` | interactions mixin | Approval prompts, clarify and component interactions |
| `_views.py` | view classes | Discord UI views and modals; `ExecApprovalView` resolves the live agent loop's pending permission through `encre.pluginapi.gateway.resolve_gateway_approval` |
| `_slash.py` | slash-command mixin | Application command registration and dispatch |
| `_backfill.py` | backfill mixin | Missed-message recovery |
| `_reactions.py` | reactions mixin | Reaction handling |
| `_voice.py` | voice mixin | Voice channel receive/playback |
| `_standalone.py` | standalone sender | Out-of-process REST delivery |
| `recovery.py` | `DiscordRecoveryStore` | Recovery cursor persistence |
| `voice_mixer.py` | `VoiceMixer`, `MixerChild` | Ambient/voice PCM mixing |
| `plugin.py` | `create_plugin` (`_DiscordConnectorPlugin`) | Plugin entry point |

- Config keys (`PlatformConfig.extra`): `token` plus behavior keys such as `require_mention`, `free_response_channels`, `allowed_channels`, `websocket_liveness_interval_seconds`, `websocket_liveness_failure_threshold`, `websocket_heartbeat_ack_max_age_seconds`, `websocket_max_latency_seconds`; environment fallback `DISCORD_BOT_TOKEN`.
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
