# `core/encre_agent/gateway/commands.py`

**Purpose** — Gateway slash-command actions for IM adapters.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 909 lines |
| Tag | — |
| `__all__` | — |
| Source | [commands.py](../../../core/encre_agent/gateway/commands.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CommandContext` | class | `class CommandContext` | Everything a command handler needs to act and reply. | PUBLIC |
| `CommandAction` | class | `class CommandAction` | One gateway command: metadata plus its async handler. | PUBLIC |
| `GatewayCommandRegistry` | class | `class GatewayCommandRegistry` | Name -> :class:`CommandAction` map for gateway commands. | PUBLIC |
| `dispatch_command` | async function | `async def dispatch_command(ctx: dict[str, Any], runner: Any, registry: GatewayCommandRegistry) -> dict[str, Any] \| None` | Route one ``command:<name>`` hook event to its action. | PUBLIC |
| `apply_session_mode` | function | `def apply_session_mode(runner: Any, session_id: str, mode: str) -> bool` | Set the slash-command mode on a live agent session. | PUBLIC |
| `build_command_registry` | function | `def build_command_registry() -> GatewayCommandRegistry` | Create the registry seeded with the built-in gateway commands. | PUBLIC |
| `register_command_hook` | function | `def register_command_hook(runner: Any, registry: GatewayCommandRegistry) -> None` | Wire the registry into the process-wide hook registry. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_VALID_MODES`, `_resolve_custom_command`, `_dispatch_custom_command`, `_cmd_new`, `_load_enabled_model_ids`, `_cmd_model`, `_cmd_set_mode`, `_cmd_init`, `_conversation_session_labels`, `_cmd_sessions`, `_cmd_resume`, `_live_agent`, `_cmd_approve`, `_cmd_deny`, `_cmd_stop`, `_cmd_compact`, `_cmd_status`

## Module constants

| Name | Value |
|---|---|
| `_VALID_MODES` | `('', 'goal', 'spec')` |

## Classes

### `CommandContext`

Visibility: **PUBLIC** · Everything a command handler needs to act and reply.

| Field | Type | Default |
|---|---|---|
| `runner` | `Any` | `` |
| `adapter` | `Any` | `` |
| `source` | `SessionSource` | `` |
| `session_key` | `str` | `` |
| `command` | `str` | `` |
| `args` | `str` | `` |
| `text` | `str` | `` |

### `CommandAction`

Visibility: **PUBLIC** · One gateway command: metadata plus its async handler.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `` |
| `handler` | `CommandHandler` | `` |
| `argument_hint` | `str` | `''` |

### `GatewayCommandRegistry`

Visibility: **PUBLIC** · Name -> :class:`CommandAction` map for gateway commands.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `register` | `def register(action: CommandAction) -> None` | Add *action* under its canonical name. | PUBLIC |
| `resolve` | `def resolve(name: str) -> CommandAction \| None` | Look up an action by name (case-insensitive). | PUBLIC |
| `list_actions` | `def list_actions() -> list[CommandAction]` | Return all registered actions in registration order. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `dispatch_command` | `async def dispatch_command(ctx: dict[str, Any], runner: Any, registry: GatewayCommandRegistry) -> dict[str, Any] \| None` | Route one ``command:<name>`` hook event to its action. | PUBLIC |
| `apply_session_mode` | `def apply_session_mode(runner: Any, session_id: str, mode: str) -> bool` | Set the slash-command mode on a live agent session. | PUBLIC |
| `build_command_registry` | `def build_command_registry() -> GatewayCommandRegistry` | Create the registry seeded with the built-in gateway commands. | PUBLIC |
| `register_command_hook` | `def register_command_hook(runner: Any, registry: GatewayCommandRegistry) -> None` | Wire the registry into the process-wide hook registry. | PUBLIC |
