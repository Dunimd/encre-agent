# `core/encre_agent/slack_cli.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 247 lines |
| Tag | — |
| `__all__` | _build_full_manifest, build_slack_manifest |
| Source | [slack_cli.py](../../core/encre_agent/slack_cli.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_DEFAULT_BOT_SCOPES`, `_DEFAULT_BOT_EVENTS`, `_SUGGESTED_PROMPTS`, `_MAX_COMMAND_NAME`, `_MAX_TEXT`, `_slash_commands`, `_build_full_manifest`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_BOT_SCOPES` | `['app_mentions:read', 'assistant:write', 'channels:history', 'channels:read', 'groups:history', 'groups:read', 'im:histo…` |
| `_DEFAULT_BOT_EVENTS` | `['app_mention', 'message.channels', 'message.groups', 'message.im', 'message.mpim', 'app_home_opened', 'app_context_chan…` |
| `_SUGGESTED_PROMPTS` | `[{'title': 'Plan a task', 'message': 'Plan how to tackle the following task: '}, {'title': 'Summarise a thread', 'messag…` |
| `_MAX_COMMAND_NAME` | `32` |
| `_MAX_TEXT` | `2000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_slash_commands` | `def _slash_commands() -> list[dict[str, str]]` | Build the manifest ``slash_commands`` entries from the command registry. | INTERNAL |
| `_build_full_manifest` | `def _build_full_manifest(bot_name: str='Encre', bot_description: str='Your Encre agent on Slack', *, request_url: str='', interactivity_url: str='', socket_mode_enabled: bool=True, extra_bot_scopes: Iterable[str]=(), extra_events: Iterable[str]=(), extra_slash_commands: Iterable[tuple[str, str]]=()) -> dict[str, Any]` | Assemble the Slack app manifest. | INTERNAL |
