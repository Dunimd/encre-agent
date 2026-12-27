# `harness/encre/loop/commands.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 79 lines |
| Tag | — |
| `__all__` | — |
| Source | [commands.py](../../../harness/encre/loop/commands.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CommandManager` | class | `class CommandManager` | Manages the active slash command lifecycle. | PUBLIC |

## Classes

### `CommandManager`

Visibility: **PUBLIC** · Manages the active slash command lifecycle.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: Any, state_mgr: Any) -> None` |  | PUBLIC |
| `set_command` | `def set_command(name: str, prompt: str, icon: str='', title: str='') -> None` | Activate (or replace) the persistent slash command. | PUBLIC |
| `clear_command` | `def clear_command() -> None` | Deactivate the persistent slash command (no-op if none active). | PUBLIC |
| `active_command_name` | `@property def active_command_name() -> str` | Name of the active slash command, or ``""`` if none is active. | PUBLIC |
