# `ea-connector-slack`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_connector_slack.plugin:create_plugin` |
| Module dir | `ea_connector_slack` |
| Source | [ea-connector-slack/](../../../core/ea_tools/ea-connector-slack) |

## Files and symbols

The adapter is split into responsibility-focused mixin modules composed by
`adapter.py`:

| Module | Symbol(s) | Responsibility |
|---|---|---|
| `adapter.py` | `SlackAdapter`, `check_slack_requirements`, `interactive_setup` | Thin composed adapter class + public re-exports |
| `common.py` | `check_slack_requirements`, retry helpers, `_extract_text_from_slack_blocks` | Shared constants, retry classification and text extraction |
| `connection.py` | `_SlackConnectionMixin` | Socket Mode connect, reconnect and team clients |
| `inbound.py` | `_SlackInboundMixin` | Event and slash-command dispatch |
| `gating.py` | `_SlackGatingMixin` | DM/channel authorization and mention policy |
| `outbound.py` | `_SlackOutboundMixin` | Web API sending and editing |
| `interactions.py` | `_SlackInteractionsMixin` | Approval and clarify prompts |
| `files.py` | `_SlackFilesMixin` | File download/upload and media caching |
| `threads.py` | `_SlackThreadsMixin` | Thread context and routing |
| `setup.py` | `_build_adapter`, `_apply_yaml_config`, `_is_connected`, `_standalone_send`, `interactive_setup` | Setup hooks and standalone delivery |
| `block_kit.py` | `render_blocks` | Markdown -> Block Kit renderer |
| `plugin.py` | `create_plugin` (`_SlackConnectorPlugin`) | Plugin entry point |

- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
