# `core/encre_agent/commands.py`

**Purpose** — Gateway-side slash-command registry wrapper.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 249 lines |
| Tag | — |
| `__all__` | — |
| Source | [commands.py](../../core/encre_agent/commands.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register_command` | function | `def register_command(name: str, description: str, handler: Callable \| None=None, subcommand_of: str \| None=None) -> None` | Add a new slash-command definition to the shared gateway registry. | PUBLIC |
| `is_gateway_known_command` | function | `def is_gateway_known_command(name: str) -> bool` | Return ``True`` if *name* is a registered Encre slash command. | PUBLIC |
| `get_command` | function | `def get_command(name: str)` | Return the :class:`SlashCommandDef` for *name*, or ``None``. | PUBLIC |
| `all_commands` | function | `def all_commands() -> dict[str, SlashCommandDef]` | Return a snapshot of the entire registry as a plain dict. | PUBLIC |
| `slack_native_slashes` | function | `def slack_native_slashes() -> list[tuple[str, str, Callable \| None]]` | Return the list of slash commands to register with Slack. | PUBLIC |
| `slack_subcommand_map` | function | `def slack_subcommand_map() -> dict[str, str]` | Return a mapping from bare subcommand names to their full slash strings. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_command` | `def register_command(name: str, description: str, handler: Callable \| None=None, subcommand_of: str \| None=None) -> None` | Add a new slash-command definition to the shared gateway registry. | PUBLIC |
| `is_gateway_known_command` | `def is_gateway_known_command(name: str) -> bool` | Return ``True`` if *name* is a registered Encre slash command. | PUBLIC |
| `get_command` | `def get_command(name: str)` | Return the :class:`SlashCommandDef` for *name*, or ``None``. | PUBLIC |
| `all_commands` | `def all_commands() -> dict[str, SlashCommandDef]` | Return a snapshot of the entire registry as a plain dict. | PUBLIC |
| `slack_native_slashes` | `def slack_native_slashes() -> list[tuple[str, str, Callable \| None]]` | Return the list of slash commands to register with Slack. | PUBLIC |
| `slack_subcommand_map` | `def slack_subcommand_map() -> dict[str, str]` | Return a mapping from bare subcommand names to their full slash strings. | PUBLIC |
