# `harness/encre/errors.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 635 lines |
| Tag | — |
| `__all__` | — |
| Source | [errors.py](../../harness/encre/errors.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ErrorCode` | class | `class ErrorCode` | Unified, exhaustive error taxonomy spanning all platform layers. | PUBLIC |
| `ErrorCategory` | class | `class ErrorCategory` | High-level category for frontend rendering (icon, color). | PUBLIC |
| `ErrorMetadata` | class | `class ErrorMetadata` | Static metadata associated with each ``ErrorCode``. | PUBLIC |
| `classify_error_code` | function | `def classify_error_code(error_text: str, status_code: int \| None=None, *, finish_reason: str \| None=None) -> ErrorCode` | Classify an error string + optional HTTP status into an ``ErrorCode``. | PUBLIC |
| `classify_exception` | function | `def classify_exception(exc: BaseException) -> ErrorCode` | Classify a raised exception (explicit `error_code`, HTTP response, transport type, then message). | PUBLIC |
| `is_context_overflow` | function | `def is_context_overflow(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* means the prompt exceeded the context window. | PUBLIC |
| `is_rate_limit` | function | `def is_rate_limit(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* is throttling / capacity pressure. | PUBLIC |
| `is_auth` | function | `def is_auth(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* is an authentication / authorization failure. | PUBLIC |
| `is_network` | function | `def is_network(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* is a transport-level failure. | PUBLIC |
| `is_server` | function | `def is_server(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* is a provider-side server failure. | PUBLIC |
| `is_retryable` | function | `def is_retryable(value: ErrorCode \| BaseException \| str) -> bool` | Whether *value* is retryable according to the taxonomy metadata. | PUBLIC |
| `get_error_metadata` | function | `def get_error_metadata(code: ErrorCode) -> ErrorMetadata` | Return metadata for *code*, falling back to UNKNOWN. | PUBLIC |
| `AgentError` | class | `class AgentError` | Structured, code-classified error for use throughout the platform. | PUBLIC |
| `WithheldError` | class | `class WithheldError` | A wrapper that suppresses an error from the UI until recovery is | PUBLIC |
| `neutralize_delimiters` | function | `def neutralize_delimiters(text: str) -> str` | Defang embedded delimiter tokens in *text* so nested-delimiter | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `ERROR_METADATA` | `dict[ErrorCode, ErrorMetadata]` |
| `_RATE_LIMIT_PATTERNS` | provider phrases meaning "throttled / capacity pressure" |
| `_CONTEXT_OVERFLOW_PATTERNS` | provider phrases meaning "the prompt did not fit" |
| `_CONTENT_REFUSAL_PATTERNS` | provider phrases meaning a content-policy refusal (`ErrorCode.MODEL_CONTENT_REFUSAL`) |
| `_PROTOCOL_ERROR_PATTERNS` | provider phrases meaning a malformed/truncated stream (`ErrorCode.MODEL_PROTOCOL_ERROR`) |
| `_TIMEOUT_EXCEPTIONS` | exception class names signalling a timeout |
| `_CONNECTION_EXCEPTIONS` | exception class names signalling a transport fault |
| `_CONTEXT_OVERFLOW_CODES` | `frozenset({CONTEXT_OVERFLOW, CONTEXT_TOO_LONG})` |
| `_RATE_LIMIT_CODES` | `frozenset({RATE_LIMIT, RATE_LIMIT_UPSTREAM, SERVER_OVERLOADED})` |
| `_AUTH_CODES` | `frozenset` of the four `AUTH_*` codes |
| `_NETWORK_CODES` | `frozenset` of the four `NETWORK_*` codes |
| `_SERVER_CODES` | `frozenset({SERVER_ERROR, SERVER_OVERLOADED})` |
| `_UNTRUSTED_DELIMITER_OPEN` | `'<untrusted_tool_result>'` |
| `_UNTRUSTED_DELIMITER_CLOSE` | `'</untrusted_tool_result>'` |
| `_NEUTRALIZE_DELIMITERS` | `neutralize_delimiters` |

## Classes

### `ErrorCode` (str, Enum)

Visibility: **PUBLIC** · Unified, exhaustive error taxonomy spanning all platform layers.
The model group also includes `MODEL_CONTENT_REFUSAL` (non-retryable),
`MODEL_PROTOCOL_ERROR` (retryable) and `MODEL_BUDGET_EXCEEDED` (non-retryable,
set explicitly by `ModelBudgetExceeded.error_code`).

### `ErrorCategory` (str, Enum)

Visibility: **PUBLIC** · High-level category for frontend rendering (icon, color).

### `ErrorMetadata`

Visibility: **PUBLIC** · Static metadata associated with each ``ErrorCode``.

| Field | Type | Default |
|---|---|---|
| `category` | `ErrorCategory` | `` |
| `retryable` | `bool` | `` |
| `message` | `str` | `` |

### `AgentError`

Visibility: **PUBLIC** · Structured, code-classified error for use throughout the platform.

| Field | Type | Default |
|---|---|---|
| `message` | `str` | `` |
| `code` | `ErrorCode` | `ErrorCode.UNKNOWN` |
| `retryable` | `bool` | `True` |
| `retry_after` | `float \| None` | `None` |
| `details` | `dict[str, Any] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `category` | `@property def category() -> ErrorCategory` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_exception` | `@classmethod def from_exception(exc: BaseException, status_code: int \| None=None, *, finish_reason: str \| None=None) -> AgentError` |  | PUBLIC |

### `WithheldError`

Visibility: **PUBLIC** · A wrapper that suppresses an error from the UI until recovery is

| Field | Type | Default |
|---|---|---|
| `exception` | `BaseException` | `` |
| `kind` | `str` | `'unknown'` |
| `_released` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `should_withhold` | `@property def should_withhold() -> bool` |  | PUBLIC |
| `consume` | `def consume() -> None` |  | PUBLIC |
| `release` | `def release() -> str` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `classify_error_code` | `def classify_error_code(error_text: str, status_code: int \| None=None, *, finish_reason: str \| None=None) -> ErrorCode` | Classify an error string + optional HTTP status into an ``ErrorCode``. | PUBLIC |
| `classify_exception` | `def classify_exception(exc: BaseException) -> ErrorCode` | Classify a raised exception into an ``ErrorCode``; an explicit `error_code` attribute wins. | PUBLIC |
| `is_context_overflow` | `def is_context_overflow(value: ErrorCode \| BaseException \| str) -> bool` | Prompt exceeded the context window. | PUBLIC |
| `is_rate_limit` | `def is_rate_limit(value: ErrorCode \| BaseException \| str) -> bool` | Throttling / capacity pressure. | PUBLIC |
| `is_auth` | `def is_auth(value: ErrorCode \| BaseException \| str) -> bool` | Authentication / authorization failure. | PUBLIC |
| `is_network` | `def is_network(value: ErrorCode \| BaseException \| str) -> bool` | Transport-level failure. | PUBLIC |
| `is_server` | `def is_server(value: ErrorCode \| BaseException \| str) -> bool` | Provider-side server failure. | PUBLIC |
| `is_retryable` | `def is_retryable(value: ErrorCode \| BaseException \| str) -> bool` | Retryable according to metadata. | PUBLIC |
| `get_error_metadata` | `def get_error_metadata(code: ErrorCode) -> ErrorMetadata` | Return metadata for *code*, falling back to UNKNOWN. | PUBLIC |
| `neutralize_delimiters` | `def neutralize_delimiters(text: str) -> str` | Defang embedded delimiter tokens in *text* so nested-delimiter | PUBLIC |
