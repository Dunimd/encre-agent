# `harness/encre/plugins/_sdk_guard_ast.py`

**Purpose** — Pure rule tables, data types and helpers for :mod:`encre.plugins.sdk_guard`.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 498 lines |
| Tag | — |
| `__all__` | — |
| Source | [_sdk_guard_ast.py](../../../harness/encre/plugins/_sdk_guard_ast.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginRejected` | class | `class PluginRejected` | Raised when a plugin bypasses the SDK; the plugin is not loaded. | PUBLIC |
| `SdkViolation` | class | `class SdkViolation` | One SDK-conformance violation, with the exact location. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_module_matches`, `_is_forbidden_module`, `_is_forbidden_sys_attr`, `_sdk_exports`, `_is_sdk_facade_module`, `_is_internal_module`, `_call_name`, `_resolve_alias`, `_fold_str`, `_callee_unsafe_details`, `_dynamic_target_allowed`, `_standalone_dynamic_allowed`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.sdk_guard')` |
| `FORBIDDEN_MODULES` | `frozenset({'socket', 'socketserver', 'subprocess', 'multiprocessing', 'pty', 'f…` |
| `SDK_PACKAGE` | `'encre.pluginapi'` |
| `INTERNAL_PACKAGES` | `('encre', 'encre_agent')` |
| `_DYNAMIC_IMPORT_EXTRA_DENY` | `frozenset({'builtins', '__builtin__', 'importlib', 'os', 'sys', 'shutil'})` |
| `_FORBIDDEN_SDK_NAMES` | `frozenset({'os', 'sys', 'subprocess', 'socket', 'socketserver', 'shutil', 'http…` |
| `FORBIDDEN_CALLS` | `frozenset({'os.system', 'os.popen', 'os.fork', 'os.forkpty', 'os.execv', 'os.ex…` |
| `FORBIDDEN_FROM_OS` | `frozenset({'system', 'popen', 'fork', 'forkpty', 'spawnl', 'spawnle', 'spawnlp'…` |
| `FORBIDDEN_ATTRS` | `frozenset({'__path__', '__globals__', '__builtins__', '__closure__', '__code__'…` |
| `_FORBIDDEN_SYS_ATTRS` | `('sys.modules', 'sys.path_hooks', 'sys.meta_path', 'sys.path_importer_cache')` |
| `_DYNAMIC_IMPORT_NAMES` | `frozenset({'__import__', 'builtins.__import__', 'importlib.import_module'})` |
| `_BENIGN_GETATTR_DUNDERS` | `('__name__', '__doc__', '__file__', '__package__', '__self__', '__cause__', '__…` |
| `_BUILTINS_MODULES` | `frozenset({'builtins', '__builtin__'})` |
| `_BARE_DANGEROUS_BUILTINS` | `frozenset({'__import__', 'eval', 'exec', 'compile', 'globals', 'getattr'})` |
| `_FORBIDDEN_FROM_MEMBERS` | `{'operator': frozenset({'attrgetter', 'methodcaller'})}` |
| `_INTROSPECTION_CALLS` | `frozenset({'operator.attrgetter', 'operator.methodcaller'})` |
| `_DANGEROUS_GETATTR_NAMES` | `frozenset({'eval', 'exec', 'compile', '__import__', 'globals', 'attrgetter', 'm…` |
| `_STRICT_FS_CALLS` | `frozenset({'os.open', 'posix.open', 'nt.open', 'os.symlink', 'posix.symlink', '…` |
| `_STRICT_FS_FROM_OS` | `frozenset({'open', 'symlink', 'link', 'mknod'})` |
| `_CALLEE_FORBIDDEN_NAMES` | `frozenset({'__builtins__', '__import__', 'builtins'})` |
| `_SDK_EXPORTS_CACHE` | `None` |
| `_STANDALONE_DYNAMIC_DENY` | `('builtins', '__builtin__', 'importlib', 'sys')` |

## Classes

### `PluginRejected` (PermissionError)

Visibility: **PUBLIC** · Raised when a plugin bypasses the SDK; the plugin is not loaded.

### `SdkViolation`

Visibility: **PUBLIC** · One SDK-conformance violation, with the exact location.

| Field | Type | Default |
|---|---|---|
| `path` | `str` | ```` |
| `line` | `int` | ```` |
| `rule` | `str` | ```` |
| `detail` | `str` | ```` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__str__` | `def __str__() -> str` |  | INTERNAL |

