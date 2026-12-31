# `harness/encre/capabilities/fs_guard.py`

**Purpose** — Writable-root guard helpers for `encre.capabilities.fs`: path normalisation helpers, protected host-control subtrees, plugin write-root classification, and the shared Windows `_winapi.CreateFile` write classifier used by both the sandbox guard and the plugin worker audit policy.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 235 lines |
| Tag | — |
| `__all__` | _active_guard_policy, _normcase, _normalise, _within, is_safe_plugin_write_root, protected_plugin_write_reason, winapi_createfile_writes |
| Source | [fs_guard.py](../../../harness/encre/capabilities/fs_guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `winapi_createfile_writes` | function | `def winapi_createfile_writes(access: Any, disposition: Any) -> bool` | True when a `_winapi.CreateFile` access/disposition requests write/create. | PUBLIC |
| `protected_plugin_write_reason` | function | `def protected_plugin_write_reason(path: Any) -> str \| None` | Why *path* is off-limits for plugin/guard writes, or `None`. | PUBLIC |
| `is_safe_plugin_write_root` | function | `def is_safe_plugin_write_root(root: Any, *, own_data_dir: str = "") -> bool` | True when *root* may be mounted as a plugin writable directory root. | PUBLIC |
| `_active_guard_policy` | function | `def _active_guard_policy() -> Any` | Current guard policy object via `sys.modules` (no import edge to guard). | INTERNAL |
| `_normalise` | function | `def _normalise(path: str \| os.PathLike[str]) -> str` | Absolute realpath normalisation for policy comparisons. | INTERNAL |
| `_normcase` | function | `def _normcase(path: str) -> str` | Case-folded slash-normalised form for policy comparisons. | INTERNAL |
| `_within` | function | `def _within(path: str, root: str) -> bool` | True when *path* equals or is nested under *root*. | INTERNAL |

## Notes

- `winapi_createfile_writes` and `_WINAPI_WRITE_ACCESS` are owned only here; `encre.sandbox.guard` and `encre.plugins._worker_io_policy` import the helper instead of carrying private copies.