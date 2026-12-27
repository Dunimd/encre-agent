# `harness/encre/backends/connection.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 548 lines |
| Tag | — |
| `__all__` | — |
| Source | [connection.py](../../../harness/encre/backends/connection.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ConnectionErrorCategory` | class | `class ConnectionErrorCategory` | Categorised connection error types for diagnostics and user messaging. | PUBLIC |
| `ConnectionErrorInfo` | class | `class ConnectionErrorInfo` | Structured information about a connection error. | PUBLIC |
| `extract_connection_error` | function | `def extract_connection_error(exc: BaseException) -> ConnectionErrorInfo \| None` | Extract structured error info from a connection-level exception. | PUBLIC |
| `format_connection_error` | function | `def format_connection_error(exc: BaseException) -> str` | Return a user-friendly diagnostic string for a connection error. | PUBLIC |
| `EndpointHealth` | class | `class EndpointHealth` | Health state for a single API endpoint (base URL). | PUBLIC |
| `ConnectionHealthMonitor` | class | `class ConnectionHealthMonitor` | Tracks connection health per endpoint and provides circuit-breaker | PUBLIC |
| `HeartbeatSession` | class | `class HeartbeatSession` | Context manager that emits periodic heartbeats during long-running | PUBLIC |

## Internal-only symbols

Do not import these across components: `_walk_cause_chain`, `_is_ssl_message`

## Classes

### `ConnectionErrorCategory` (Enum)

Visibility: **PUBLIC** · Categorised connection error types for diagnostics and user messaging.

### `ConnectionErrorInfo`

Visibility: **PUBLIC** · Structured information about a connection error.

| Field | Type | Default |
|---|---|---|
| `category` | `ConnectionErrorCategory` | `` |
| `code` | `str` | `''` |
| `message` | `str` | `''` |
| `is_ssl` | `bool` | `False` |

### `EndpointHealth`

Visibility: **PUBLIC** · Health state for a single API endpoint (base URL).

| Field | Type | Default |
|---|---|---|
| `url` | `str` | `` |
| `consecutive_failures` | `int` | `0` |
| `total_failures` | `int` | `0` |
| `total_requests` | `int` | `0` |
| `last_failure_time` | `float` | `0.0` |
| `last_error` | `str` | `''` |
| `degraded_since` | `float` | `0.0` |

### `ConnectionHealthMonitor`

Visibility: **PUBLIC** · Tracks connection health per endpoint and provides circuit-breaker

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(consecutive_threshold: int=3, recovery_grace: float=300.0) -> None` | Initialize the connection health monitor. | PUBLIC |
| `record_success` | `def record_success(url: str) -> None` | Record a successful connection to *url*. | PUBLIC |
| `record_failure` | `def record_failure(url: str, error: str='') -> None` | Record a connection failure to *url*. | PUBLIC |
| `is_degraded` | `def is_degraded(url: str) -> bool` | Return ``True`` if *url* is currently degraded (circuit open). | PUBLIC |
| `get_health` | `def get_health(url: str) -> EndpointHealth \| None` | Return the health info for *url*, or ``None`` if unknown. | PUBLIC |
| `get_all_health` | `def get_all_health() -> dict[str, dict[str, Any]]` | Return health info for all tracked endpoints. | PUBLIC |
| `reset` | `def reset(url: str \| None=None) -> None` | Reset health for *url*, or all endpoints if ``None``. | PUBLIC |

### `HeartbeatSession`

Visibility: **PUBLIC** · Context manager that emits periodic heartbeats during long-running

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(total_delay: float, interval: float=30.0, label: str='', on_heartbeat: Any=None) -> None` | Initialize a heartbeat session. | PUBLIC |
| `__aenter__` | `async def __aenter__() -> HeartbeatSession` |  | PUBLIC |
| `__aexit__` | `async def __aexit__(*args: Any) -> None` |  | PUBLIC |
| `heartbeat_every` | `@asynccontextmanager @staticmethod async def heartbeat_every(interval: float=30.0, label: str='', on_heartbeat: Any=None) -> AsyncIterator[None]` | Context manager that runs a background heartbeat task. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `extract_connection_error` | `def extract_connection_error(exc: BaseException) -> ConnectionErrorInfo \| None` | Extract structured error info from a connection-level exception. | PUBLIC |
| `format_connection_error` | `def format_connection_error(exc: BaseException) -> str` | Return a user-friendly diagnostic string for a connection error. | PUBLIC |
