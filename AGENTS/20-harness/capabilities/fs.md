# `harness/encre/capabilities/fs.py`

**Purpose** — Filesystem seam: the only way the agent writes to disk.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 698 lines |
| Tag | — |
| `__all__` | FsDenied, add_root, atomic_write, compute_diff, confine, copy_file, copy_tree, ensure_private_dir, exists, file_lock, file_size, is_dir, is_file, is_safe_plugin_write_root, is_writable, iter_bytes, protected_plugin_write_reason, list_dir, makedirs, move, open_append, read_bytes, read_text, remove, remove_dir, remove_root, remove_tree, rename, set_roots, temp_dir, temp_file, use_roots, writable_roots, write_bytes, write_exclusive, write_text |
| Source | [fs.py](../../../harness/encre/capabilities/fs.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `FsDenied` | class | `class FsDenied` | Raised when a path escapes the mounted writable roots. | PUBLIC |
| `writable_roots` | function | `def writable_roots() -> tuple[str, ...]` | Currently mounted writable roots, resolved to real paths. | PUBLIC |
| `set_roots` | function | `def set_roots(paths: Iterable[str \| os.PathLike[str]]) -> None` | Replace the process-wide writable mount table. | PUBLIC |
| `use_roots` | function | `@contextlib.contextmanager def use_roots(paths: Iterable[str \| os.PathLike[str]]) -> Iterator[tuple[str, ...]]` | Bind writable roots for the current execution context only. | PUBLIC |
| `add_root` | function | `def add_root(path: str \| os.PathLike[str]) -> bool` | Mount one additional directory writable for this process. | PUBLIC |
| `remove_root` | function | `def remove_root(path: str \| os.PathLike[str]) -> bool` | Unmount a previously added writable root; ``False`` when absent. | PUBLIC |
| `protected_plugin_write_reason` | function | `def protected_plugin_write_reason(path: Any) -> str \| None` | Why *path* is off-limits for plugin/guard writes, or ``None``. | PUBLIC |
| `is_safe_plugin_write_root` | function | `def is_safe_plugin_write_root(root: Any, *, own_data_dir: str='') -> bool` | True when *root* may be mounted as a plugin writable directory root. | PUBLIC |
| `confine` | function | `def confine(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None, roots: Iterable[str \| os.PathLike[str]] \| None=None) -> str` | Resolve *path* and assert it is writable under a mounted root. | PUBLIC |
| `is_writable` | function | `def is_writable(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Non-raising :func:`confine` used by policy checks and the UI. | PUBLIC |
| `read_text` | function | `def read_text(path: str \| os.PathLike[str], encoding: str='utf-8') -> str` | Read a text file. | PUBLIC |
| `read_bytes` | function | `def read_bytes(path: str \| os.PathLike[str]) -> bytes` | Read a binary file (same read policy as :func:`read_text`). | PUBLIC |
| `is_file` | function | `def is_file(path: str \| os.PathLike[str]) -> bool` | True when *path* resolves to an existing regular file. | PUBLIC |
| `is_dir` | function | `def is_dir(path: str \| os.PathLike[str]) -> bool` | True when *path* resolves to an existing directory. | PUBLIC |
| `file_size` | function | `def file_size(path: str \| os.PathLike[str]) -> int` | Size of *path* in bytes (raises ``OSError`` when missing or unreadable). | PUBLIC |
| `compute_diff` | function | `def compute_diff(before: str, after: str) -> str` | Unified diff body between two text snapshots (headerless hunks). | PUBLIC |
| `atomic_write` | function | `def atomic_write(path: str \| os.PathLike[str], data: bytes, *, root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True, mode: int \| None=None) -> str` | Atomically replace *path* with *data*, inside the mounted roots. | PUBLIC |
| `file_lock` | function | `@contextlib.contextmanager def file_lock(path: str \| os.PathLike[str], *, timeout_seconds: float=30.0) -> Iterator[None]` | Hold the single exclusive lock for *path* (thread- and process-wide). | PUBLIC |
| `write_text` | function | `def write_text(path: str \| os.PathLike[str], text: str, *, encoding: str='utf-8', root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True) -> str` | Atomically write *text* (UTF-8 by default). | PUBLIC |
| `write_bytes` | function | `def write_bytes(path: str \| os.PathLike[str], data: bytes, *, root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True, mode: int \| None=None) -> str` | Atomically write *data* bytes (same contract as :func:`atomic_write`). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_WINDOWS_DEVICE_NAMES`, `_ROOTS_LOCK`, `_LockState`, `_LOCKS_GUARD`, `_default_roots`, `_normalise`, `_normcase`, `_within`, `_check_device`, `_use_process_roots`, `_SECRET_FALLBACK_DIRS`, `_PERSISTENCE_BASENAMES`, `_active_guard_policy`, `_precheck_write_parent`, `_clear_stray_directory`, `_replace_with_retry`, `_fsync_directory`, `_acquire_os_lock`, `_release_os_lock`

`_use_process_roots()` temporarily sets the task-scoped roots `ContextVar` to `None` so trusted host work (guard host boundary) uses the process mount table; the previous scope is restored on exit.

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `_DENIED_WRITE_PREFIXES` | `('/dev/', '/proc/', '/sys/', '/dev/fd/', '/proc/self/fd/', '//./', '//?/globalr…` |
| `_SYSTEM_READONLY` | `('/etc/', '/bin/', '/sbin/', '/usr/', '/boot/', '/root/', '/system/', '/library…` |
| `_WINDOWS_DEVICE_NAMES` | `{'AUX', 'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',…` |
| `_ROOTS` | `[]` |
| `_ROOTS_LOCK` | `threading.RLock()` |
| `_ROOTS_VAR` | `ContextVar('encre_fs_writable_roots', default=None)` |
| `_LOCKS` | `{}` |
| `_LOCKS_GUARD` | `threading.Lock()` |
| `_PROTECTED_DATA_SUBTREES` | `{'plugins': 'installed plugin code and host plugin metadata are read-only', 'pl…` |
| `_SECRET_FALLBACK_DIRS` | `frozenset({'.ssh', '.gnupg', '.aws', '.kube', '.azure'})` |
| `_PERSISTENCE_BASENAMES` | `frozenset({'.bashrc', '.zshrc', '.bash_profile', '.zprofile', '.profile', '.git…` |

## Classes

### `FsDenied` (PermissionError)

Visibility: **PUBLIC** · Raised when a path escapes the mounted writable roots.

### `_LockState`

Visibility: **INTERNAL** · Per-path lock state: a thread reentrant guard over one OS lock.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `writable_roots` | `def writable_roots() -> tuple[str, ...]` | Currently mounted writable roots, resolved to real paths. | PUBLIC |
| `set_roots` | `def set_roots(paths: Iterable[str \| os.PathLike[str]]) -> None` | Replace the process-wide writable mount table. | PUBLIC |
| `use_roots` | `@contextlib.contextmanager def use_roots(paths: Iterable[str \| os.PathLike[str]]) -> Iterator[tuple[str, ...]]` | Bind writable roots for the current execution context only. | PUBLIC |
| `add_root` | `def add_root(path: str \| os.PathLike[str]) -> bool` | Mount one additional directory writable for this process. | PUBLIC |
| `remove_root` | `def remove_root(path: str \| os.PathLike[str]) -> bool` | Unmount a previously added writable root; ``False`` when absent. | PUBLIC |
| `protected_plugin_write_reason` | `def protected_plugin_write_reason(path: Any) -> str \| None` | Why *path* is off-limits for plugin/guard writes, or ``None``. | PUBLIC |
| `is_safe_plugin_write_root` | `def is_safe_plugin_write_root(root: Any, *, own_data_dir: str='') -> bool` | True when *root* may be mounted as a plugin writable directory root. | PUBLIC |
| `confine` | `def confine(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None, roots: Iterable[str \| os.PathLike[str]] \| None=None) -> str` | Resolve *path* and assert it is writable under a mounted root. | PUBLIC |
| `is_writable` | `def is_writable(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Non-raising :func:`confine` used by policy checks and the UI. | PUBLIC |
| `read_text` | `def read_text(path: str \| os.PathLike[str], encoding: str='utf-8') -> str` | Read a text file. | PUBLIC |
| `read_bytes` | `def read_bytes(path: str \| os.PathLike[str]) -> bytes` | Read a binary file (same read policy as :func:`read_text`). | PUBLIC |
| `is_file` | `def is_file(path: str \| os.PathLike[str]) -> bool` | True when *path* resolves to an existing regular file. | PUBLIC |
| `is_dir` | `def is_dir(path: str \| os.PathLike[str]) -> bool` | True when *path* resolves to an existing directory. | PUBLIC |
| `file_size` | `def file_size(path: str \| os.PathLike[str]) -> int` | Size of *path* in bytes (raises ``OSError`` when missing or unreadable). | PUBLIC |
| `compute_diff` | `def compute_diff(before: str, after: str) -> str` | Unified diff body between two text snapshots (headerless hunks). | PUBLIC |
| `atomic_write` | `def atomic_write(path: str \| os.PathLike[str], data: bytes, *, root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True, mode: int \| None=None) -> str` | Atomically replace *path* with *data*, inside the mounted roots. | PUBLIC |
| `file_lock` | `@contextlib.contextmanager def file_lock(path: str \| os.PathLike[str], *, timeout_seconds: float=30.0) -> Iterator[None]` | Hold the single exclusive lock for *path* (thread- and process-wide). | PUBLIC |
| `write_text` | `def write_text(path: str \| os.PathLike[str], text: str, *, encoding: str='utf-8', root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True) -> str` | Atomically write *text* (UTF-8 by default). | PUBLIC |
| `write_bytes` | `def write_bytes(path: str \| os.PathLike[str], data: bytes, *, root: str \| os.PathLike[str] \| None=None, mkdirs: bool=True, mode: int \| None=None) -> str` | Atomically write *data* bytes (same contract as :func:`atomic_write`). | PUBLIC |
