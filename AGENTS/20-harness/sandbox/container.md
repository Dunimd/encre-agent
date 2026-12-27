# `harness/encre/sandbox/container.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.sandbox` |
| Size | 399 lines |
| Tag | — |
| `__all__` | — |
| Source | [container.py](../../../harness/encre/sandbox/container.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreContainerSandbox` | class | `class EncreContainerSandbox` |  | PUBLIC |

## Classes

### `EncreContainerSandbox`

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(workspace: str, config: SandboxConfig \| None=None) -> None` |  | PUBLIC |
| `_build_docker_command` | `def _build_docker_command(command: str) -> list[str]` |  | INTERNAL |
| `_kill_current_container` | `def _kill_current_container() -> None` | Best-effort kill of the current one-shot container (timeout path). | INTERNAL |
| `_build_seccomp_profile` | `def _build_seccomp_profile() -> str \| None` |  | INTERNAL |
| `execute` | `def execute(command: str, timeout: int \| None=None) -> SandboxResult` |  | PUBLIC |
| `execute_async` | `async def execute_async(command: str, timeout: int \| None=None) -> SandboxResult` |  | PUBLIC |
| `run_container` | `def run_container() -> str` |  | PUBLIC |
| `exec_in_container` | `def exec_in_container(command: str) -> SandboxResult` |  | PUBLIC |
| `stop_container` | `def stop_container() -> None` |  | PUBLIC |
| `close` | `def close() -> None` | Stop and remove Docker container, clean up seccomp tempfiles. | PUBLIC |
| `cleanup` | `def cleanup() -> None` |  | PUBLIC |
| `is_available` | `def is_available() -> bool` |  | PUBLIC |
| `__enter__` | `def __enter__() -> EncreContainerSandbox` |  | PUBLIC |
| `__exit__` | `def __exit__(*args: object) -> None` |  | PUBLIC |
