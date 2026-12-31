# `harness/encre/backends/retry_budget.py`

**Purpose** — Shared per-request model attempt/deadline budget (SPEC C.3).

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 79 lines |
| Tag | — |
| `__all__` | — |
| Source | [retry_budget.py](../../../harness/encre/backends/retry_budget.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RequestAttemptBudget` | class | `class RequestAttemptBudget` | Single attempt + deadline budget spanning transport and recovery. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_REQUEST_MAX_RETRIES` | `3` |
| `CURRENT_ATTEMPT_BUDGET` | `ContextVar('encre_request_attempt_budget', default=None)` |

## Classes

### `RequestAttemptBudget`

Visibility: **PUBLIC** · Single attempt + deadline budget spanning transport and recovery.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(budget: Any=None, *, max_retries: int=DEFAULT_REQUEST_MAX_RETRIES, timeout_seconds: float \| None=None) -> None` |  | INTERNAL |
| `deadline_remaining` | `def deadline_remaining() -> float \| None` | Seconds left before the shared deadline (``None`` = unbounded). | PUBLIC |
| `deadline_expired` | `@property def deadline_expired() -> bool` |  | PUBLIC |
| `spend` | `def spend() -> bool` | Consume one retry unit from the single shared counter (or local cap). | PUBLIC |
