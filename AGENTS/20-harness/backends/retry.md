# `harness/encre/backends/retry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 760 lines |
| Tag | — |
| `__all__` | — |
| Source | [retry.py](../../../harness/encre/backends/retry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RetryEvent` | class | `class RetryEvent` | Emitted before a retry sleep, analogous to ``SystemAPIErrorMessage``. | PUBLIC |
| `RetryConfig` | class | `class RetryConfig` | Configuration for the layered retry engine. | PUBLIC |
| `retry_with_backoff` | function | `def retry_with_backoff(config: RetryConfig=DEFAULT_RETRY_CONFIG) -> Callable[[F], F]` | Decorator that adds layered retry logic to an async function or generator. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_walk_cause_chain`, `_CONTEXT_OVERFLOW_PATTERN`, `_OVERLOADED_PATTERN`, `_is_context_overflow`, `_parse_context_overflow`, `_is_overloaded_error`, `_try_read_body`, `_is_connection_error`, `_is_stale_connection`, `_529_STATUS`, `_CONTEXT_OVERFLOW_SAFETY_BUFFER`, `_CONTEXT_OVERFLOW_FLOOR_TOKENS`, `_get_retry_after`, `_get_rate_limit_reset`, `_is_retryable_status`, `_compute_delay`, `_RetryState`, `_notify_on_retry`, `_spend_transport_budget`, `_notify_fallback`, `_notify_auth_required`, `_sleep_with_heartbeat`, `_wrap_async_gen`

## Module constants

| Name | Value |
|---|---|
| `F` | `TypeVar('F', bound=Callable[..., Any])` |
| `RETRY_NOTICE_SINK` | `ContextVar` carrying the per-turn retry observer |
| `RETRY_BUDGET_SINK` | `ContextVar` carrying the turn's shared `RetryBudget` |
| `_CONTEXT_OVERFLOW_PATTERN` | `re.compile('input length and `max_tokens` exceed context limit:\\s*(\\d+)\\s*\\+\\s*(\\d+)\\s*>\\s*(\\d+)')` |
| `_OVERLOADED_PATTERN` | `re.compile('"type"\\s*:\\s*"overloaded_error"')` |
| `DEFAULT_RETRY_CONFIG` | `RetryConfig()` |
| `_529_STATUS` | `529` |
| `_CONTEXT_OVERFLOW_SAFETY_BUFFER` | `1000` |
| `_CONTEXT_OVERFLOW_FLOOR_TOKENS` | `3000` |

## Classes

### `RetryEvent`

Visibility: **PUBLIC** · Emitted before a retry sleep, analogous to ``SystemAPIErrorMessage``.

| Field | Type | Default |
|---|---|---|
| `attempt` | `int` | `` |
| `max_retries` | `int` | `` |
| `delay_ms` | `int` | `` |
| `error_class` | `ErrorCode` | `` |
| `status_code` | `int` | `` |
| `message` | `str` | `` |

### `RetryConfig`

Visibility: **PUBLIC** · Configuration for the layered retry engine.

| Field | Type | Default |
|---|---|---|
| `max_retries` | `int` | `8` |
| `base_delay` | `float` | `2.0` |
| `max_delay` | `float` | `120.0` |
| `retryable_status_codes` | `set[int]` | `field(default_factory=lambda: {429, 502, 503, 504})` |
| `retryable_exceptions` | `set[type[Exception]]` | `field(default_factory=lambda: {httpx.TimeoutException, httpx.ConnectError, httpx…` |
| `rate_limit_retries` | `int` | `8` |
| `consecutive_529_threshold` | `int` | `3` |
| `query_source` | `str \| None` | `None` |
| `on_fallback_triggered` | `Callable[..., Any] \| None` | `None` |
| `on_auth_required` | `Callable[..., Any] \| None` | `None` |
| `on_retry` | `Callable[..., Any] \| None` | `None` |
| `persistent_retry` | `bool` | `False` |
| `persistent_max_delay` | `float` | `300.0` |
| `heartbeat_interval` | `float` | `30.0` |
| `adjust_max_tokens_on_overflow` | `bool` | `False` |

### `_RetryState`

Visibility: **INTERNAL** · Mutable state for a single retry loop invocation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: RetryConfig) -> None` |  | PUBLIC |
| `record_error` | `def record_error(exc: Exception) -> None` |  | PUBLIC |
| `should_fallback` | `def should_fallback() -> bool` | True when consecutive 529s exceed the threshold. | PUBLIC |
| `compute_delay` | `def compute_delay() -> float` |  | PUBLIC |
| `check_context_overflow` | `def check_context_overflow() -> int \| None` | If body indicates a context overflow, return a reduced ``max_tokens``. | PUBLIC |
| `make_retry_event` | `def make_retry_event(delay_ms: int, attempt: int \| None=None) -> RetryEvent` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `retry_with_backoff` | `def retry_with_backoff(config: RetryConfig=DEFAULT_RETRY_CONFIG) -> Callable[[F], F]` | Decorator that adds layered retry logic to an async function or generator. | PUBLIC |
