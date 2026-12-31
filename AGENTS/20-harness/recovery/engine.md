# `harness/encre/recovery/engine.py`

**Purpose** — The single recovery engine for the agent platform. Owns model-round,
post-stream and tool-call recovery decisions with one budget and one taxonomy.

| Field | Value |
|---|---|
| Package | `harness.encre.recovery` |
| Size | 1305 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../harness/encre/recovery/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RecoveryAction` | class | `class RecoveryAction(str, Enum)` | Unified decision vocabulary for model rounds and tool calls. | PUBLIC |
| `RecoveryDecision` | class | `class RecoveryDecision` | Result of a recovery decision, shared by every layer. | PUBLIC |
| `PostStreamAction` | class | `class PostStreamAction(str, Enum)` | What to do after the model finishes streaming. | PUBLIC |
| `PostStreamDecision` | class | `class PostStreamDecision` | Result of post-stream recovery classification. | PUBLIC |
| `RecoveryState` | class | `class RecoveryState` | Tracks recovery state for a single tool execution within a turn. | PUBLIC |
| `RecoveryConfig` | class | `class RecoveryConfig` | Global recovery behavior configuration. | PUBLIC |
| `compute_backoff` | function | `def compute_backoff(attempt: int, base: float=1.0, max_wait: float=60.0) -> float` | Exponential backoff with jitter. | PUBLIC |
| `compute_args_hash` | function | `def compute_args_hash(args: dict[str, Any]) -> str` | Stable short hash of a tool-args dict (content-addressed, order-free). | PUBLIC |
| `IdempotencyRecord` | class | `class IdempotencyRecord` | One journal entry for a guarded tool call. | PUBLIC |
| `IdempotencyLedger` | class | `class IdempotencyLedger` | Append-only idempotency journal for guarded tool calls. | PUBLIC |
| `RetryBudget` | class | `class RetryBudget` | Purely numeric retry budget: per-scope turn limits + a session cap. | PUBLIC |
| `RecoveryEngine` | class | `class RecoveryEngine` | Single owner of every recovery decision and counter for one agent loop. | PUBLIC |
| `RetryableExecutor` | class | `class RetryableExecutor` | Wraps a tool execution function with automatic retry and recovery. | PUBLIC |
| `IdempotencyJournalError` | class | `class IdempotencyJournalError` | Raised when the idempotency journal cannot be read or durably appended. | PUBLIC |
| `make_idem_key` | function | `def make_idem_key(tool_name: str, args: dict[str, Any], *, call_id: str='', session_id: str='') -> str` | Build an idempotency key scoped by call identity and argument digest. | PUBLIC |
| `is_error_result` | function | `def is_error_result(result: Any) -> bool` | Whether a tool's return value represents a deterministic failure. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_RETRY_FAMILY_ACTIONS`, `_IDEM_SAFE_CODES`, `_BUCKET_TRANSIENT`, `_BUCKET_MODEL`, `_BUCKET_INPUT`, `_BUCKET_DENIED`, `_BUCKET_NOT_FOUND`, `_BUCKET_TOOL`, `_BUCKET_UNKNOWN`, `_error_bucket`
`_BUCKET_*`, `_error_bucket`

## Module constants

| Name | Value |
|---|---|
| `EMPTY_RESPONSE_RETRY_LIMIT` | `2` |
| `TRUNCATED_TOOL_CALL_RETRY_LIMIT` | `2` |
| `UNKNOWN_ERROR_RETRY_LIMIT` | `1` |
| `NETWORK_RETRY_LIMIT` | `2` |
| `SERVER_RETRY_LIMIT` | `2` |
| `MAX_TOTAL_RECOVERIES_PER_TURN` | `6` |
| `_RETRY_FAMILY_ACTIONS` | `frozenset({RecoveryAction.RETRY, RETRY_WITH_BACKOFF})` |
| `_IDEM_SAFE_CODES` | `frozenset` of `ErrorCode` values that fail before applying any effect |

## Model-error decision ladder

`decide_model` evaluates, in order: reactive compact → model fallback →
network retry → server retry → transient fallback → auth → unknown retry →
release.

- **Model fallback** fires immediately for `rate_limit` / `RATE_LIMIT_UPSTREAM`
  and for `ErrorCategory.MODEL` errors (retrying a throttled or unusable model
  is pointless).
- **Transient fallback** fires only after the `network`/`server` retry budgets
  are exhausted (network errors included, so a dead endpoint cycles instead of
  surfacing the failure).
- Both fallback branches require `model_pool_enabled` (default `True`),
  `model_pool_fallback_enabled` (default `True`), `can_fallback(config)`, and a
  free `model` budget unit; `model_pool_max_fallbacks > 0` caps switches per
  turn (`_pool_fallbacks_this_turn`, reset by `reset_for_new_turn`).

## Classes

### `RecoveryAction` (Enum)

Visibility: **PUBLIC** · Model actions: `CONTINUE`, `FALLBACK_CONTINUE`,
`COMPACT_CONTINUE`, `CONSUMED`, `RELEASE`, `RETRY`. Tool actions: `RETRY`,
`RETRY_WITH_BACKOFF`, `SKIP`. `SKIP` is a terminal failure carrying the original
error back to the model -- it is never reported as a successful or degraded tool
result. There is no implicit tool fallback chain and no fabricated arg correction.

### `RecoveryDecision`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `action` | `RecoveryAction` | `` |
| `detail` | `str` | `''` |
| `delay` | `float` | `0.0` |
| `message` | `str` | `''` |
| `error_code` | `str` | `'unknown'` |
| `error_category` | `str` | `'unknown'` |

### `RecoveryState`

Visibility: **PUBLIC** · Tracks recovery state for a single tool execution within a turn.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `tool_args` | `dict[str, Any]` | `` |
| `attempts` | `int` | `0` |
| `max_retries` | `int` | `3` |
| `last_error` | `str` | `''` |
| `last_category` | `ErrorCode` | `ErrorCode.UNKNOWN` |
| `recovery_history` | `list[RecoveryDecision]` | `field(default_factory=list)` |
| `succeeded` | `bool` | `False` |
| `final_result` | `str` | `''` |
| `raw_result` | `Any` | `None` |

### `RecoveryConfig`

Visibility: **PUBLIC** · Global recovery behavior configuration.

| Field | Type | Default |
|---|---|---|
| `MAX_RETRIES` | `int` | `3` |
| `BASE_BACKOFF_SECONDS` | `float` | `1.0` |
| `MAX_BACKOFF_SECONDS` | `float` | `60.0` |
| `BACKOFF_MULTIPLIER` | `float` | `2.0` |

### `IdempotencyRecord`

Visibility: **PUBLIC** · One journal entry for a guarded tool call.

| Field | Type | Default |
|---|---|---|
| `key` | `str` | `` |
| `turn_key` | `str` | `` |
| `tool_name` | `str` | `` |
| `args_hash` | `str` | `` |
| `status` | `str` | `'unknown'` |
| `result_summary` | `str` | `''` |
| `ts` | `float` | `field(default_factory=time.time)` |
| `capability_id` | `str` | `''` |
| `side_effect` | `str` | `''` |
| `idempotency` | `str` | `''` |

### `IdempotencyLedger`

Visibility: **PUBLIC** · Append-only idempotency journal for guarded tool calls.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_key: str) -> None` | Bind the journal to a session's `StorePort` key (`<key>/idempotency.jsonl`). | PUBLIC |
| `key` | `@property def key() -> str` | Store key of this journal. | PUBLIC |
| `_load` | `def _load() -> None` | Rebuild the in-memory index from the journal (newest wins). | INTERNAL |
| `_evict_locked` | `def _evict_locked() -> None` | Bound the in-memory index (caller holds ``_lock``). | INTERNAL |
| `_append_locked` | `def _append_locked(record: IdempotencyRecord) -> None` | Append one record to the journal (caller holds ``_lock``). | INTERNAL |
| `lookup` | `def lookup(key: str) -> IdempotencyRecord \| None` | Return the latest record for ``key``, or ``None``. | PUBLIC |
| `records` | `def records() -> list[IdempotencyRecord]` | Snapshot of all indexed records (oldest to newest). | PUBLIC |
| `unknown_records` | `def unknown_records() -> list[IdempotencyRecord]` | Records still in the in-flight ``unknown`` state. | PUBLIC |
| `mark_started` | `def mark_started(key: str, tool_name: str, args: dict[str, Any], turn_key: str='', *, capability_id: str='', side_effect: str='', idempotency: str='', call_id: str='') -> None` | Journal an in-flight attempt (status ``unknown``) with optional capability/effect metadata. | PUBLIC |
| `mark_result` | `def mark_result(key: str, status: str, result_summary: str='', turn_key: str='', *, raw_result: Any=None, has_raw: bool=False) -> None` | Journal a terminal status for ``key`` (append-only overwrite; preserves capability/effect metadata). | PUBLIC |
| `by_call` | `def by_call(call_id: str, args_hash: str='') -> list[IdempotencyRecord]` | Return records matching ``call_id`` (and optionally ``args_hash``). | PUBLIC |

### `RetryBudget`

Visibility: **PUBLIC** · Purely numeric retry budget: per-scope turn limits + a session cap.

| Field | Type | Default |
|---|---|---|
| `TURN_SCOPE_LIMITS` | `ClassVar[dict[str, int]]` | `{'model': 6, 'tool': 8, 'compact': 3}` |
| `SESSION_TOTAL_LIMIT` | `ClassVar[int]` | `40` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `reset_turn` | `def reset_turn() -> None` | Clear per-turn counters (session counters are never reset). | PUBLIC |
| `try_spend` | `def try_spend(scope: str, amount: int=1) -> bool` | Spend ``amount`` units of ``scope``; ``False`` means denied. | PUBLIC |
| `exhausted` | `def exhausted(scope: str) -> bool` | Whether ``scope`` has no turn budget left. | PUBLIC |
| `turn_spent` | `@property def turn_spent() -> dict[str, int]` | Snapshot of per-turn spend by scope (for audit views). | PUBLIC |
| `session_spent` | `@property def session_spent() -> int` | Total units spent this session. | PUBLIC |

### `RecoveryEngine`

Visibility: **PUBLIC** · Single owner of every recovery decision and counter for one agent loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(budget: RetryBudget \| None=None) -> None` |  | PUBLIC |
| `set_tier_probe` | `def set_tier_probe(probe: Callable[[], bool] \| None) -> None` | Attach a callable reporting whether the active model is light-tier. | PUBLIC |
| `reset_for_new_turn` | `def reset_for_new_turn() -> None` | Reset per-model-call counters (budget is NOT reset). | PUBLIC |
| `reset_session` | `def reset_session() -> None` | Reset tool-level session failure counters. | PUBLIC |
| `can_attempt_recovery` | `def can_attempt_recovery() -> bool` | Whether the per-turn recovery budget still allows an attempt. | PUBLIC |
| `decide_model` | `def decide_model(exc: BaseException, *, error_code: ErrorCode \| None=None, config: Any=None, compact_engine: Any=None, session: Any=None, backend: Any=None, system_prompt: str='', tool_call_buffers: dict \| None=None, turn_count: int=0) -> RecoveryDecision` | Decide the next step after a model call fails. | PUBLIC |
| `decide_post_stream` | `def decide_post_stream(*, finish_reason: str \| None=None, is_empty: bool=False, is_truncated: bool=False, tool_call_buffers: dict \| None=None, text_parts: list[str] \| None=None, thinking_parts: list[str] \| None=None, config: Any=None, session: Any=None, turn_count: int=0) -> PostStreamDecision` | Decide the next step after a stream finishes. | PUBLIC |
| `decide_tool` | `def decide_tool(tool_name: str, tool_args: dict[str, Any], error_message: str, attempt: int) -> RecoveryDecision` | Decide the next step after a tool call fails (budget-aware). | PUBLIC |
| `_decide_tool_uncapped` | `def _decide_tool_uncapped(_tool_args: dict[str, Any], error_message: str, attempt: int) -> RecoveryDecision` | Taxonomy-driven decision tree (no budget accounting). | INTERNAL |
| `infer_correction` | `@staticmethod def infer_correction(state: RecoveryState) -> str` | Derive a human-readable correction from recovery history. | PUBLIC |
| `infer_correction_from_history` | `@staticmethod def infer_correction_from_history(recovery_history: list[RecoveryDecision], tool_name: str='') -> str` | Derive a human-readable correction from a list of recovery decisions. | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | Audit snapshot of recovery counters and budget spend. | PUBLIC |

### `RetryableExecutor`

Visibility: **PUBLIC** · Wraps a tool execution function with automatic retry and recovery.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(recovery: RecoveryEngine \| None=None) -> None` |  | PUBLIC |
| `execute` | `async def execute(tool_name: str, tool_args: dict[str, Any], execute_fn: Callable[[dict[str, Any]], Any], on_retry: Callable[[RecoveryDecision, int], None] \| None=None, *, idempotency: IdempotencyLedger \| None=None, idem_key: str='', turn_key: str='', capability_id: str='', side_effect: str='', idempotency_mode: str='', call_id: str='') -> RecoveryState` | Execute a tool with automatic retry/recovery; capability/effect metadata is written on the journal start record. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `compute_backoff` | `def compute_backoff(attempt: int, base: float=1.0, max_wait: float=60.0) -> float` | Exponential backoff with jitter. | PUBLIC |
| `compute_args_hash` | `def compute_args_hash(args: dict[str, Any]) -> str` | Stable short hash of a tool-args dict (content-addressed, order-free). | PUBLIC |

## Notes

- `RecoveryEngine.decide_post_stream()` charges one shared `model` retry-budget unit for every granted slot-escalation, max-tokens, empty-response or truncated-tool-call retry. Budget denial or per-call limit exhaustion returns `PostStreamAction.STOP` (or `FALL_THROUGH` for non-empty max-tokens text), ending the retry loop rather than spinning without bound.
- The numeric budget is reset once per run and re-armed only by a completed `EndOfTurn`; post-stream retry iterations cannot reset it themselves.
