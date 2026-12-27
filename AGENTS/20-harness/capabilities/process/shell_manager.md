# `harness/encre/capabilities/process/shell_manager.py`

**Purpose** — Background shell manager.  `spawn` launches every background command through `spawn_confined_shell(launch, cwd=cwd, workspace=workspace)`; `read_new_output` / `kill` / `list_shells` envelopes carry the honest `isolation` and `capabilities` of the spawned process.  `exit_code` is published only after the stdout/stderr drain tasks have flushed, so a fast command's final output is never lost to the exit race.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 349 lines |
| Tag | — |
| `__all__` | — |
| Source | [shell_manager.py](../../../../harness/encre/capabilities/process/shell_manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BackgroundShellManager` | class | `class BackgroundShellManager` | Process-wide registry of backgrounded shells. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_one_shot_launch`, `_ShellRecord`

## Classes

### `_ShellRecord`

Visibility: **INTERNAL** · ShellRecord.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `command` | `str` | `` |
| `cwd` | `str` | `` |
| `started_at` | `float` | `` |
| `process` | `ConfinedProcess` | `` |
| `stdout_buf` | `bytearray` | `field(default_factory=bytearray)` |
| `stderr_buf` | `bytearray` | `field(default_factory=bytearray)` |
| `stdout_offset` | `int` | `0` |
| `stderr_offset` | `int` | `0` |
| `exit_code` | `int \| None` | `None` |
| `reader_tasks` | `list[asyncio.Task]` | `field(default_factory=list)` |
| `finished_at` | `float \| None` | `None` |
| `isolation` | `str` | `'none'` |
| `capabilities` | `dict[str, object]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `running` | `@property def running() -> bool` | Running. | PUBLIC |

### `BackgroundShellManager`

Visibility: **PUBLIC** · Process-wide registry of backgrounded shells.

| Field | Type | Default |
|---|---|---|
| `_instance` | `BackgroundShellManager \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Init. | PUBLIC |
| `instance` | `@classmethod def instance() -> BackgroundShellManager` | Instance. | PUBLIC |
| `spawn` | `async def spawn(command: str, cwd: str \| None=None, terminal: str='auto', workspace: str \| None=None, grants: dict[str, Any] \| None=None, env: dict[str, str] \| None=None) -> _ShellRecord` | Spawn a shell command in the background and return its record. | PUBLIC |
| `_drain` | `async def _drain(rec: _ShellRecord, stream: str) -> None` | Drain. | INTERNAL |
| `_trim` | `def _trim(rec: _ShellRecord, stream: str, buf: bytearray) -> None` | Trim *buf* to the ring size, advancing the offset cursor. | INTERNAL |
| `_wait` | `async def _wait(rec: _ShellRecord) -> None` | Wait; publish the exit code only after the drain tasks flush. | INTERNAL |
| `read_new_output` | `def read_new_output(shell_id: str) -> dict[str, Any]` | Read new output. | PUBLIC |
| `kill` | `async def kill(shell_id: str, force: bool=False) -> dict[str, Any]` | Kill. | PUBLIC |
| `list_shells` | `def list_shells() -> list[dict[str, Any]]` | List shells. | PUBLIC |

<!-- sandbox-cli-grants -->
## Grant passthrough

- `BackgroundShellManager.spawn(..., grants=None, env=None)` forwards `grants` and manifest `env` to the confined terminal session.
