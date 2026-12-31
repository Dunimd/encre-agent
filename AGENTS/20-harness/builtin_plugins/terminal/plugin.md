# `harness/encre/builtin_plugins/terminal/plugin.py`

**Purpose** — Built-in terminal plugin (shell + background sessions + process control).

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.terminal` |
| Size | 81 lines |
| Tag | — |
| `__all__` | — |
| Source | [plugin.py](../../../../harness/encre/builtin_plugins/terminal/plugin.py) |

Declares `resources={"network": ["*"], "network_listen": ["*"], "file_read": ["**"], "file_write": ["**"], "process_spawn": ["*"]}` for the built-in terminal capability; all host access goes through `encre.pluginapi`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_plugin` | function | `def create_plugin() -> EncrePlugin` |  | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TerminalPlugin`

## Classes

### `_TerminalPlugin` (EncrePlugin)

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_tools` | `def get_tools() -> list` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_plugin` | `def create_plugin() -> EncrePlugin` |  | PUBLIC |
