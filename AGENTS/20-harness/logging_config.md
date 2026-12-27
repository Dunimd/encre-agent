# `harness/encre/logging_config.py`

**Purpose** — Structured logging configuration for Encre.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 530 lines |
| Tag | — |
| `__all__` | — |
| Source | [logging_config.py](../../harness/encre/logging_config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_log_dir` | function | `def get_log_dir()` | Return the Encre data directory that hosts the active log file. | PUBLIC |
| `get_log_file` | function | `def get_log_file()` | Return the full path to the active log file. | PUBLIC |
| `get_recent_logs` | function | `def get_recent_logs(n: int=200) -> list[str]` | Return the last *n* lines from the active log file as a list of strings. | PUBLIC |
| `setup_logging` | function | `def setup_logging(level: str='INFO', json_format: bool=False, log_file: str='', rotation: str \| None='10 MB', retention: str \| None='7 days', intercept_stdlib: bool=True) -> None` | Configure Encre logging (`rotation`/`retention` accept `None` to disable). | PUBLIC |
| `get_logger` | function | `def get_logger(name: str='encre') -> Any` | Return a logger for *name*. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_StdlibLogger`, `_get_loguru_serializer`, `_LoguruCompat`

## Classes

### `_StdlibLogger`

Visibility: **INTERNAL** · Thin wrapper that exposes a loguru-like API backed by stdlib ``logging``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str='encre') -> None` | Create the wrapper around a named stdlib logger. | PUBLIC |
| `_log` | `def _log(level: int, message: str, *args: Any, **kwargs: Any) -> None` | Emit a record at an explicit numeric level. | INTERNAL |
| `trace` | `def trace(message: str, *args: Any, **kwargs: Any) -> None` | Log at the finest ``trace`` level (below ``DEBUG``). | PUBLIC |
| `debug` | `def debug(message: str, *args: Any, **kwargs: Any) -> None` | Log a ``DEBUG``-level message. | PUBLIC |
| `info` | `def info(message: str, *args: Any, **kwargs: Any) -> None` | Log an ``INFO``-level message. | PUBLIC |
| `success` | `def success(message: str, *args: Any, **kwargs: Any) -> None` | Log a ``SUCCESS``-level message (between ``INFO`` and ``WARNING``). | PUBLIC |
| `warning` | `def warning(message: str, *args: Any, **kwargs: Any) -> None` | Log a ``WARNING``-level message. | PUBLIC |
| `error` | `def error(message: str, *args: Any, **kwargs: Any) -> None` | Log an ``ERROR``-level message. | PUBLIC |
| `exception` | `def exception(message: str, *args: Any, **kwargs: Any) -> None` | Log an ``ERROR`` message and attach the current exception traceback. | PUBLIC |
| `critical` | `def critical(message: str, *args: Any, **kwargs: Any) -> None` | Log a ``CRITICAL``-level message. | PUBLIC |

### `_LoguruCompat`

Visibility: **INTERNAL** · Wrap a bound loguru logger with stdlib-logging call semantics.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(lg: Any) -> None` |  | PUBLIC |
| `_render` | `@staticmethod def _render(message: Any, args: tuple[Any, ...]) -> str` |  | INTERNAL |
| `_dispatch` | `def _dispatch(method: str, message: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None` |  | INTERNAL |
| `trace` | `def trace(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `debug` | `def debug(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `info` | `def info(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `success` | `def success(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `warning` | `def warning(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `error` | `def error(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `critical` | `def critical(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `exception` | `def exception(message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `log` | `def log(level: Any, message: Any, *args: Any, **kwargs: Any) -> None` |  | PUBLIC |
| `bind` | `def bind(**kw: Any) -> _LoguruCompat` |  | PUBLIC |
| `opt` | `def opt(**kw: Any) -> _LoguruCompat` |  | PUBLIC |
| `__getattr__` | `def __getattr__(item: str) -> Any` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_log_dir` | `def get_log_dir()` | Return the Encre data directory that hosts the active log file. | PUBLIC |
| `get_log_file` | `def get_log_file()` | Return the full path to the active log file. | PUBLIC |
| `get_recent_logs` | `def get_recent_logs(n: int=200) -> list[str]` | Return the last *n* lines from the active log file as a list of strings. | PUBLIC |
| `setup_logging` | `def setup_logging(level: str='INFO', json_format: bool=False, log_file: str='', rotation: str \| None='10 MB', retention: str \| None='7 days', intercept_stdlib: bool=True) -> None` | Configure Encre logging (`rotation`/`retention` accept `None` to disable). | PUBLIC |
| `get_logger` | `def get_logger(name: str='encre') -> Any` | Return a logger for *name*. | PUBLIC |

## Behaviour notes

- `setup_logging()` writes to `stderr` only unless the caller passes `log_file`. The harness
  never picks a default disk path — file logging (and its location) is a product decision;
  `encre_agent.server.service` installs the daemon's own file handler.

