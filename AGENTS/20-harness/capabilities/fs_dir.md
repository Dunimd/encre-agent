# `harness/encre/capabilities/fs_dir.py`

**Purpose** — Directory, copy/move and temp-file primitives of the filesystem seam.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 352 lines |
| Tag | — |
| `__all__` | — |
| Source | [fs_dir.py](../../../harness/encre/capabilities/fs_dir.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `makedirs` | function | `def makedirs(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Create a directory tree inside the mounts. | PUBLIC |
| `ensure_private_dir` | function | `def ensure_private_dir(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Create a directory readable only by the current user (secret stores). | PUBLIC |
| `list_dir` | function | `def list_dir(path: str \| os.PathLike[str]) -> list[str]` | Names inside *path*, sorted; empty when it does not exist. | PUBLIC |
| `remove` | function | `def remove(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Delete a file inside the mounts; ``False`` when it was already gone. | PUBLIC |
| `remove_dir` | function | `def remove_dir(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Remove an empty directory inside the mounts (``False`` when missing). | PUBLIC |
| `exists` | function | `def exists(path: str \| os.PathLike[str]) -> bool` | True when *path* exists (symlinks resolve, loops count as missing). | PUBLIC |
| `default_workspace` | function | `def default_workspace() -> Path` | The workspace mount as a :class:`Path`, for callers that need one. | PUBLIC |
| `iter_bytes` | function | `def iter_bytes(path: str \| os.PathLike[str], *, chunk_size: int=65536) -> Iterator[bytes]` | Stream *path* in bounded chunks (constant memory for large files). | PUBLIC |
| `open_append` | function | `def open_append(path: str \| os.PathLike[str], *, encoding: str='utf-8', newline: str \| None='', root: str \| os.PathLike[str] \| None=None, roots: Iterable[str \| os.PathLike[str]] \| None=None)` | Open *path* for text append inside the mounts and return the handle. | PUBLIC |
| `write_exclusive` | function | `def write_exclusive(path: str \| os.PathLike[str], text: str, *, encoding: str='utf-8', mode: int=384) -> str` | Create *path* exclusively (``O_EXCL``) and write *text*. | PUBLIC |
| `rename` | function | `def rename(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Move *src* onto *dst* (atomic replace) inside the mounts. | PUBLIC |
| `temp_file` | function | `def temp_file(suffix: str='', prefix: str='tmp', *, mode: str='wb', encoding: str \| None=None, directory: str \| os.PathLike[str] \| None=None)` | Create a confined temporary file with bounded name attempts and return an owned open handle carrying ``.name``. | PUBLIC |
| `temp_dir` | function | `def temp_dir(prefix: str='tmp', *, directory: str \| os.PathLike[str] \| None=None) -> str` | Create a confined temporary directory with bounded name attempts and return its real path. | PUBLIC |

## Bounded temp creation (2026-12-31)

`temp_file` and `temp_dir` precheck `_fs._precheck_write_parent` and then create paths directly with `os.open(O_EXCL)` / `os.mkdir` for at most `_TEMP_MAX_ATTEMPTS = 64` collision attempts. Non-collision `OSError` (for example a sandbox guard denial or Windows `PermissionError`) propagates immediately instead of inheriting stdlib `tempfile`'s `TMP_MAX = 10,000` retry loop; `temp_file` returns `_TempFileHandle`, which forwards file operations and preserves the real path on `.name` with `delete=False` semantics.
| `copy_file` | function | `def copy_file(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Copy one file inside the mounts (metadata preserved). | PUBLIC |
| `copy_tree` | function | `def copy_tree(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, dirs_exist_ok: bool=False, ignore=None, symlinks: bool=False, ignore_dangling_symlinks: bool=False, root: str \| os.PathLike[str] \| None=None) -> str` | Copy a directory tree into a destination inside the mounts. | PUBLIC |
| `move` | function | `def move(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Move a file or directory inside the mounts. | PUBLIC |
| `remove_tree` | function | `def remove_tree(path: str \| os.PathLike[str], *, ignore_errors: bool=False, root: str \| os.PathLike[str] \| None=None) -> str` | Delete a directory tree inside the mounts. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_makedirs_parent`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.capabilities.fs')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_makedirs_parent` | `def _makedirs_parent(parent: str) -> None` | Create *parent* via native dir helper when present, else ``os.makedirs``. | INTERNAL |
| `makedirs` | `def makedirs(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Create a directory tree inside the mounts. | PUBLIC |
| `ensure_private_dir` | `def ensure_private_dir(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Create a directory readable only by the current user (secret stores). | PUBLIC |
| `list_dir` | `def list_dir(path: str \| os.PathLike[str]) -> list[str]` | Names inside *path*, sorted; empty when it does not exist. | PUBLIC |
| `remove` | `def remove(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Delete a file inside the mounts; ``False`` when it was already gone. | PUBLIC |
| `remove_dir` | `def remove_dir(path: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> bool` | Remove an empty directory inside the mounts (``False`` when missing). | PUBLIC |
| `exists` | `def exists(path: str \| os.PathLike[str]) -> bool` | True when *path* exists (symlinks resolve, loops count as missing). | PUBLIC |
| `default_workspace` | `def default_workspace() -> Path` | The workspace mount as a :class:`Path`, for callers that need one. | PUBLIC |
| `iter_bytes` | `def iter_bytes(path: str \| os.PathLike[str], *, chunk_size: int=65536) -> Iterator[bytes]` | Stream *path* in bounded chunks (constant memory for large files). | PUBLIC |
| `open_append` | `def open_append(path: str \| os.PathLike[str], *, encoding: str='utf-8', newline: str \| None='', root: str \| os.PathLike[str] \| None=None, roots: Iterable[str \| os.PathLike[str]] \| None=None)` | Open *path* for text append inside the mounts and return the handle. | PUBLIC |
| `write_exclusive` | `def write_exclusive(path: str \| os.PathLike[str], text: str, *, encoding: str='utf-8', mode: int=384) -> str` | Create *path* exclusively (``O_EXCL``) and write *text*. | PUBLIC |
| `rename` | `def rename(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Move *src* onto *dst* (atomic replace) inside the mounts. | PUBLIC |
| `temp_file` | `def temp_file(suffix: str='', prefix: str='tmp', *, mode: str='wb', encoding: str \| None=None, directory: str \| os.PathLike[str] \| None=None)` | Create a confined temporary file and return the open handle. | PUBLIC |
| `temp_dir` | `def temp_dir(prefix: str='tmp', *, directory: str \| os.PathLike[str] \| None=None) -> str` | Create a confined temporary directory and return its real path. | PUBLIC |
| `copy_file` | `def copy_file(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Copy one file inside the mounts (metadata preserved). | PUBLIC |
| `copy_tree` | `def copy_tree(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, dirs_exist_ok: bool=False, ignore=None, symlinks: bool=False, ignore_dangling_symlinks: bool=False, root: str \| os.PathLike[str] \| None=None) -> str` | Copy a directory tree into a destination inside the mounts. | PUBLIC |
| `move` | `def move(src: str \| os.PathLike[str], dst: str \| os.PathLike[str], *, root: str \| os.PathLike[str] \| None=None) -> str` | Move a file or directory inside the mounts. | PUBLIC |
| `remove_tree` | `def remove_tree(path: str \| os.PathLike[str], *, ignore_errors: bool=False, root: str \| os.PathLike[str] \| None=None) -> str` | Delete a directory tree inside the mounts. | PUBLIC |

## Core hardening (2026-12-27)

- `open_append(path, *, encoding='utf-8', newline='', root=..., roots=...)` now accepts keyword-only `root`/`roots` confinement overrides; `encre.capabilities.ssh` passes its session roots so append writes stay confined. Existing positional/default behavior is unchanged.

## Guarded temp creation (2026-12-31)

- `temp_file` and `temp_dir` run `_fs._precheck_write_parent(base, base)` before calling `NamedTemporaryFile` / `mkdtemp`. On Windows a guard denial raises `PermissionError`, which `tempfile` retries up to `TMP_MAX` (10,000) when `os.access(dir, W_OK)` is true; prechecking fails fast on deterministic guard denials instead of producing thousands of warning lines per call.
