# `harness/encre/plugins/_worker_io_policy.py`

**Purpose** — Filesystem policy helpers for the subprocess worker audit hook.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 252 lines |
| Tag | — |
| `__all__` | — |
| Source | [_worker_io_policy.py](../../../harness/encre/plugins/_worker_io_policy.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `hook_enter` | function | `def hook_enter() -> bool` | Reentrancy guard so path checks inside the audit hook never recurse. | PUBLIC |
| `hook_exit` | function | `def hook_exit() -> None` | Release the audit-hook reentrancy guard. | PUBLIC |
| `open_writes` | function | `def open_writes(mode: Any, flags: Any) -> bool` | True when an ``open`` audit event (``mode`` str or ``None`` + flags) writes. | PUBLIC |
| `winapi_createfile_writes` | function | `def winapi_createfile_writes(access: Any, disposition: Any) -> bool` | True when ``_winapi.CreateFile`` access/disposition requests write/create. | PUBLIC |
| `is_secret_path` | function | `def is_secret_path(absolute: str, guard: Any=None) -> bool` | True for host credential stores / private keys, using the guard's single rule. | PUBLIC |
| `is_secret_dir` | function | `def is_secret_dir(absolute: str, guard: Any=None) -> bool` | True when *absolute* names a credential or host trust-store directory. | PUBLIC |
| `check_file` | function | `def check_file(path: str, write: bool, *, static_roots: tuple[str, ...], enforce: Callable[[str, str], None], guard: Any=None) -> None` | Arbitrate one file operation in the worker (import-time or RPC-time). | PUBLIC |
| `handle_worker_event` | function | `def handle_worker_event(event: str, args: tuple, *, check_file: Callable[[str, bool], None], enforce: Callable[[str, str], None], guard: Any=None) -> bool` | Handle non-socket audit events for the worker hook. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `PATH_WRITE_EVENTS` | `{'os.remove': (0,), 'os.rmdir': (0,), 'os.mkdir': (0,), 'os.rename': (0, 1), 'o…` |
| `KERNEL_DENY_EVENTS` | `frozenset({'ctypes.dlopen', 'ctypes.dlsym', 'ctypes.call_function', 'winreg.Ope…` |
| `_WINAPI_WRITE_ACCESS` | `1073741824 \| 268435456 \| 2 \| 4 \| 256 \| 65536 \| 262144 \| 524288` |
| `_TLS` | `threading.local()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `hook_enter` | `def hook_enter() -> bool` | Reentrancy guard so path checks inside the audit hook never recurse. | PUBLIC |
| `hook_exit` | `def hook_exit() -> None` | Release the audit-hook reentrancy guard. | PUBLIC |
| `open_writes` | `def open_writes(mode: Any, flags: Any) -> bool` | True when an ``open`` audit event (``mode`` str or ``None`` + flags) writes. | PUBLIC |
| `winapi_createfile_writes` | `def winapi_createfile_writes(access: Any, disposition: Any) -> bool` | True when ``_winapi.CreateFile`` access/disposition requests write/create. | PUBLIC |
| `is_secret_path` | `def is_secret_path(absolute: str, guard: Any=None) -> bool` | True for host credential stores / private keys, using the guard's single rule. | PUBLIC |
| `is_secret_dir` | `def is_secret_dir(absolute: str, guard: Any=None) -> bool` | True when *absolute* names a credential or host trust-store directory. | PUBLIC |
| `check_file` | `def check_file(path: str, write: bool, *, static_roots: tuple[str, ...], enforce: Callable[[str, str], None], guard: Any=None) -> None` | Arbitrate one file operation in the worker (import-time or RPC-time). | PUBLIC |
| `handle_worker_event` | `def handle_worker_event(event: str, args: tuple, *, check_file: Callable[[str, bool], None], enforce: Callable[[str, str], None], guard: Any=None) -> bool` | Handle non-socket audit events for the worker hook. | PUBLIC |
