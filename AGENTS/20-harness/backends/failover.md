# `harness/encre/backends/failover.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 428 lines |
| Tag | — |
| `__all__` | — |
| Source | [failover.py](../../../harness/encre/backends/failover.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BackendHealth` | class | `class BackendHealth` | Health tracking for a single backend in the failover chain. | PUBLIC |
| `FailoverBackend` | class | `class FailoverBackend` | Backend that chains multiple backends with automatic failover. | PUBLIC |

## Classes

### `BackendHealth`

Visibility: **PUBLIC** · Health tracking for a single backend in the failover chain.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `healthy` | `bool` | `True` |
| `consecutive_failures` | `int` | `0` |
| `consecutive_529_errors` | `int` | `0` |
| `last_checked` | `float` | `0.0` |
| `last_error` | `str` | `''` |
| `total_requests` | `int` | `0` |
| `total_failures` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `record_success` | `def record_success() -> None` | Reset failure counters after a successful request. | PUBLIC |
| `record_failure` | `def record_failure(error: str, is_overloaded: bool=False) -> None` | Record a failed request and update health state. | PUBLIC |

### `FailoverBackend` (BaseBackend)

Visibility: **PUBLIC** · Backend that chains multiple backends with automatic failover.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(backends: list[tuple[str, BaseBackend]], retry_config: RetryConfig=DEFAULT_RETRY_CONFIG, connection_monitor: ConnectionHealthMonitor \| None=None, **kwargs: Any) -> None` | Initialize the failover backend. | PUBLIC |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request with automatic failover. | PUBLIC |
| `_fire_fallback` | `def _fire_fallback(failed_name: str) -> None` | Invoke the fallback callback with original -> next model info. | INTERNAL |
| `_is_overloaded_error` | `@staticmethod def _is_overloaded_error(error_text: str) -> bool` | Heuristic: does the error text indicate a 529 / overloaded response? | INTERNAL |
| `_is_overloaded_exception` | `@staticmethod def _is_overloaded_exception(exc: Exception) -> bool` | Check if an exception represents a 529 / overloaded condition. | INTERNAL |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | Delegate tool-calling capability to the primary backend. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Delegate the context window size to the primary backend. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Delegate thinking-token support to the primary backend. | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` | Delegate prompt-caching support to the primary backend. | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` | Delegate token counting to the primary backend. | PUBLIC |
| `get_health` | `def get_health() -> dict[str, dict[str, Any]]` | Return a per-backend health snapshot for diagnostics. | PUBLIC |
| `active_backend_name` | `@property def active_backend_name() -> str` | Return the name of the backend most recently attempted/active. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close every backend in the chain, ignoring individual errors. | PUBLIC |
