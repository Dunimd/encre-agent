# `core/encre_agent/protocol/handlers/terminal.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 306 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [terminal.py](../../../../core/encre_agent/protocol/handlers/terminal.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TerminalHandlers` | class | `class TerminalHandlers` | Embedded terminal lifecycle handlers. | PUBLIC |

## Classes

### `TerminalHandlers`

Visibility: **PUBLIC** · Embedded terminal lifecycle handlers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_terminal_list_shells` | `async def _h_terminal_list_shells(ws: Any, msg: ClientTerminalListShells) -> None` | Advertise the shells this machine can launch. | INTERNAL |
| `_h_terminal_spawn` | `async def _h_terminal_spawn(ws: Any, msg: ClientTerminalSpawn) -> None` | Start a shell subprocess and begin streaming its output. | INTERNAL |
| `_h_terminal_write` | `async def _h_terminal_write(ws: Any, msg: ClientTerminalWrite) -> None` | Forward keystrokes to a running terminal. | INTERNAL |
| `_h_terminal_resize` | `async def _h_terminal_resize(ws: Any, msg: ClientTerminalResize) -> None` | Recorded as accepted but deliberately a no-op. | INTERNAL |
| `_h_terminal_kill` | `async def _h_terminal_kill(ws: Any, msg: ClientTerminalKill) -> None` | Terminate a terminal, escalating to a hard kill if it hangs. | INTERNAL |
