# `core/encre_agent/protocol/handlers/terminal.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 396 lines |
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
| `_h_terminal_list_shells` | `async def _h_terminal_list_shells(ws: Any, msg: ClientTerminalListShells) -> None` | Return the host-probed shells from the harness process capability (`discover_shells()`), no hardcoded list. |
| `_h_background_shells_list` | `async def _h_background_shells_list(ws: Any, msg: ClientBackgroundShellsList) -> None` | Return running harness-managed background shells for the requested session (`list_background_shells(session_id=..., running_only=True)`) as a `background_shells` event; never includes sidebar PTYs. | INTERNAL |
| `_h_terminal_spawn` | `async def _h_terminal_spawn(ws: Any, msg: ClientTerminalSpawn) -> None` | Honour the persisted `terminal_shell` / `terminal_start_dir` settings: when the request shell is omitted/`auto`, use the configured shell (or `default_shell_path()` when `auto`); resolve explicit shells via `shell_executable()`. Cwd follows `terminal_start_dir`: `home` (default) uses the user's home directory; `workspace` uses the connection's workspace folder (failing if missing), else the current session's `sessions/<id>/files/` directory (creating/using the session as needed). It never defaults to the host data root. | INTERNAL |
| `_h_terminal_write` | `async def _h_terminal_write(ws: Any, msg: ClientTerminalWrite) -> None` | Forward keystrokes to a running terminal. | INTERNAL |
| `_h_terminal_resize` | `async def _h_terminal_resize(ws: Any, msg: ClientTerminalResize) -> None` | Recorded as accepted but deliberately a no-op. | INTERNAL |
| `_h_terminal_kill` | `async def _h_terminal_kill(ws: Any, msg: ClientTerminalKill) -> None` | Terminate a terminal, escalating to a hard kill if it hangs. | INTERNAL |
