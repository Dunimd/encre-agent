# `harness/encre/capabilities/process/spawn.py`

**Purpose** — Single source of truth for ALL subprocess spawning in Encre.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 563 lines |
| Tag | — |
| `__all__` | — |
| Source | [spawn.py](../../../../harness/encre/capabilities/process/spawn.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `OneshotResult` | class | `class OneshotResult` | Outcome of a ``run_oneshot`` execution. | PUBLIC |
| `hidden_subprocess_kwargs` | function | `def hidden_subprocess_kwargs() -> dict[str, Any]` | Return ``**kwargs`` that guarantee no visible terminal window. | PUBLIC |
| `windows_hide_flags` | function | `def windows_hide_flags() -> int` | Return the host creation flag that suppresses a child console window. | PUBLIC |
| `create_subprocess_exec` | async function | `async def create_subprocess_exec(*args: Any, **kwargs: Any) -> asyncio.subprocess.Process` | Spawn a child process with window suppression applied. | PUBLIC |
| `create_subprocess_run` | function | `def create_subprocess_run(cmd_parts: list[str], timeout: float \| None=None, **kwargs: Any) -> subprocess.CompletedProcess` | Run a synchronous subprocess with window suppression applied. | PUBLIC |
| `create_subprocess_shell` | async function | `async def create_subprocess_shell(command: str, **kwargs: Any) -> asyncio.subprocess.Process` | Spawn a shell command line with window suppression applied. | PUBLIC |
| `run_oneshot` | async function | `async def run_oneshot(command: str, *, cwd: str \| None=None, timeout: float \| None=None, stop_event: asyncio.Event \| None=None, env: dict[str, str] \| None=None, max_output: int \| None=None) -> OneshotResult` | Execute *command* in a one-shot shell with the long-task contract. | PUBLIC |
| `create_popen` | function | `def create_popen(cmd_parts: list[str], **kwargs: Any) -> subprocess.Popen` | Spawn a long-lived child process with window suppression applied. | PUBLIC |
| `kill_tree` | function | `def kill_tree(pid: int, force: bool=True) -> None` | Alias of :func:`kill_process_tree` for the long-task contract. | PUBLIC |
| `kill_process_tree` | function | `def kill_process_tree(pid: int, force: bool=False) -> None` | Terminate *pid* and all its children, cross-platform. | PUBLIC |
| `run_oneshot_text` | function | `def run_oneshot_text(cmd_parts: list[str], *, timeout: float \| None=None, cwd: str \| None=None, env: dict[str, str] \| None=None) -> dict[str, Any]` | Run a command vector to completion and return plain data. | PUBLIC |
| `pid_exists` | function | `def pid_exists(pid: int) -> bool` | Return whether a live process with *pid* exists on this host. | PUBLIC |
| `read_process_cmdline` | function | `def read_process_cmdline(pid: int) -> str \| None` | Return the joined command line of *pid*, or ``None`` when unreadable. | PUBLIC |
| `read_process_start_time` | function | `def read_process_start_time(pid: int) -> float \| None` | Return *pid*'s creation time in epoch seconds, or ``None``. | PUBLIC |
| `list_processes` | function | `def list_processes(name_filter: str='', limit: int=50, sort: str='memory') -> dict[str, Any]` | Return a filtered, sorted snapshot of host processes. | PUBLIC |
| `terminate_process_tree` | function | `def terminate_process_tree(pid: int, force: bool=False) -> dict[str, Any]` | Terminate *pid* and its child tree, refusing protected/bound pids. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_inject_creationflags`, `_decode_output`, `_PROTECTED_PROCESS_IDS`

## Classes

### `OneshotResult`

Visibility: **PUBLIC** · Outcome of a ``run_oneshot`` execution.

| Field | Type | Default |
|---|---|---|
| `stdout` | `bytes` | `b''` |
| `stderr` | `bytes` | `b''` |
| `exit_code` | `int` | `0` |
| `elapsed_ms` | `int` | `0` |
| `interrupted` | `bool` | `False` |
| `timed_out` | `bool` | `False` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `hidden_subprocess_kwargs` | `def hidden_subprocess_kwargs() -> dict[str, Any]` | Return ``**kwargs`` that guarantee no visible terminal window. | PUBLIC |
| `windows_hide_flags` | `def windows_hide_flags() -> int` | Return the host creation flag that suppresses a child console window. | PUBLIC |
| `create_subprocess_exec` | `async def create_subprocess_exec(*args: Any, **kwargs: Any) -> asyncio.subprocess.Process` | Spawn a child process with window suppression applied. | PUBLIC |
| `create_subprocess_run` | `def create_subprocess_run(cmd_parts: list[str], timeout: float \| None=None, **kwargs: Any) -> subprocess.CompletedProcess` | Run a synchronous subprocess with window suppression applied. | PUBLIC |
| `create_subprocess_shell` | `async def create_subprocess_shell(command: str, **kwargs: Any) -> asyncio.subprocess.Process` | Spawn a shell command line with window suppression applied. | PUBLIC |
| `run_oneshot` | `async def run_oneshot(command: str, *, cwd: str \| None=None, timeout: float \| None=None, stop_event: asyncio.Event \| None=None, env: dict[str, str] \| None=None, max_output: int \| None=None) -> OneshotResult` | Execute *command* in a one-shot shell with the long-task contract. | PUBLIC |
| `create_popen` | `def create_popen(cmd_parts: list[str], **kwargs: Any) -> subprocess.Popen` | Spawn a long-lived child process with window suppression applied. | PUBLIC |
| `kill_tree` | `def kill_tree(pid: int, force: bool=True) -> None` | Alias of :func:`kill_process_tree` for the long-task contract. | PUBLIC |
| `kill_process_tree` | `def kill_process_tree(pid: int, force: bool=False) -> None` | Terminate *pid* and all its children, cross-platform. | PUBLIC |
| `list_processes` | `def list_processes(name_filter: str='', limit: int=50, sort: str='memory') -> dict[str, Any]` | Return a filtered, sorted host process snapshot (`pid`, `ppid`, `name`, `status`, `memory_percent`). | PUBLIC |
| `terminate_process_tree` | `def terminate_process_tree(pid: int, force: bool=False) -> dict[str, Any]` | Graceful-then-force termination of a process tree with protected/own pid refusal and result details. | PUBLIC |

## Core hardening (2026-12-27)

- Added `read_process_cmdline(pid)` (psutil, returns `None` for `pid <= 0` or any lookup failure) and exported it from `encre.capabilities.process`; product `gateway/status.py` delegates to it.
- Added `list_processes(name_filter, limit, sort)` and `terminate_process_tree(pid, force)` so plugins/tools no longer import `psutil` directly; protected pids `0/1/4` and the current process are refused inside the capability seam.
