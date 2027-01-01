# `harness/encre/capabilities/process/terminal_manager.py`

**Purpose** — Persistent terminal session manager.  Shell discovery/availability lives in `shell_discovery.py` (`discover_shells`, `default_shell_path`, `resolve_shell`); `execute` resolves the requested terminal against probed availability and raises `FileNotFoundError` when none exists.  On every platform `_spawn` launches the probed shell through `spawn_confined_shell(launch, cwd=cwd, workspace=workspace)` so the session runs inside the OS confinement core; each result envelope carries the honest `isolation`, `enforcement` completeness (`full` with OS isolation, `partial` on the degraded path) and `capabilities` reported by the spawned process.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 636 lines |
| Tag | — |
| `__all__` | — |
| Source | [terminal_manager.py](../../../../harness/encre/capabilities/process/terminal_manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TerminalSessionManager` | class | `class TerminalSessionManager` | Singleton that manages persistent terminal sessions per terminal type. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_ENCRE_MARKER`, `_MARKER_COUNTER`, `_next_marker`, `_split_marker_line`, `_SessionRecord`

## Module constants

| Name | Value |
|---|---|
| `_ENCRE_MARKER` | `'__ENCRE_DONE_{:08x}__'` |
| `_MARKER_COUNTER` | `0` |

## Classes

### `_SessionRecord`

Visibility: **INTERNAL**

| Field | Type | Default |
|---|---|---|
| `terminal` | `str` | `` |
| `cwd` | `str` | `` |
| `process` | `ConfinedProcess` | `` |
| `started_at` | `float` | `` |
| `cmd_count` | `int` | `0` |
| `lock` | `asyncio.Lock` | `field(default_factory=asyncio.Lock)` |
| `isolation` | `str` | `'none'` |
| `enforcement` | `str` | `'partial'` |
| `capabilities` | `dict[str, object]` | `field(default_factory=dict)` |
| `loop` | `asyncio.AbstractEventLoop \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `running` | `@property def running() -> bool` |  | PUBLIC |

### `TerminalSessionManager`

Visibility: **PUBLIC** · Singleton that manages persistent terminal sessions per terminal type.

| Field | Type | Default |
|---|---|---|
| `_instance` | `TerminalSessionManager \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `instance` | `@classmethod def instance() -> TerminalSessionManager` |  | PUBLIC |
| `execute` | `async def execute(terminal: str, command: str, cwd: str \| None=None, timeout: int=120, on_chunk=None, stop_event: asyncio.Event \| None=None, workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> dict[str, Any]` | Send *command* to a persistent *terminal* session and return the output. | PUBLIC |
| `_session_key` | `@staticmethod def _session_key(terminal: str, cwd: str \| None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> tuple[str, str, str, str]` |  | INTERNAL |
| `_get_or_create` | `async def _get_or_create(terminal: str, cwd: str, workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> _SessionRecord` |  | INTERNAL |
| `_spawn` | `async def _spawn(terminal: str, cwd: str, workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> _SessionRecord` |  | INTERNAL |
| `_send_command` | `async def _send_command(session: _SessionRecord, command: str, timeout: int, started: float, on_chunk=None, stop_event: asyncio.Event \| None=None) -> dict[str, Any]` |  | INTERNAL |
| `_kill_session` | `async def _kill_session(session: _SessionRecord) -> None` | Kill *session*'s process tree without dropping the record. | INTERNAL |
| `_remove_session_locked` | `def _remove_session_locked(session: _SessionRecord) -> None` | Forget *session* from the registry; caller must hold `_lock`. | INTERNAL |
| `_do_terminate_session` | `async def _do_terminate_session(session: _SessionRecord) -> None` | Unshielded teardown body; never raises (safe to run detached). | INTERNAL |
| `_drop_session` | `async def _drop_session(session: _SessionRecord) -> None` | Release pipe handles and forget the session record. | INTERNAL |
| `_terminate_session` | `async def _terminate_session(session: _SessionRecord) -> None` | Kill *session*'s process tree and drop it from the live list. | INTERNAL |
| `_do_cleanup_all` | `async def _do_cleanup_all() -> None` | Unshielded bulk-teardown body; never raises (safe to run detached). | INTERNAL |
| `cleanup_all` | `async def cleanup_all() -> None` | Kill all active terminal sessions and release pipe handles. | PUBLIC |

## Module-level functions

Shell discovery/availability helpers live in `shell_discovery.py`; this module imports `resolve_shell`, `shell_launch_argv` and `marker_cmd` for session execution only.

## Core hardening (2026-12-27)

- `_send_command` selects the shell line ending per platform (`\r\n` on Windows, `\n` on POSIX) instead of always writing CRLF; POSIX shells no longer receive a trailing `\r` in commands (which broke e.g. `sleep`).

<!-- sandbox-cli-grants -->
## Grant-aware sessions

- `execute(..., grants=None, env=None)` / `_get_or_create(...)` / `_spawn(...)` forward `grants` and manifest `env` to `spawn_confined_shell`.
- `_session_key(terminal, cwd, grants, env)` is a 4-tuple adding sorted-JSON grants and env fingerprints so terminals with different effective grant policies or manifest environments never share a shell; stale-retry reuses the same key.  `_SessionRecord.key` records the key actually registered, and `_remove_session_locked` evicts by that exact key on error teardown and `_drop_session`; `_sessions` is keyed by `tuple[str, str, str, str]`.

## Sandbox posture

- `TerminalSessionManager.execute(..., posture=None)` forwards the posture into `_get_or_create` / `_spawn` → `spawn_confined_shell`; `_session_key` includes it so different postures never share a shell.
