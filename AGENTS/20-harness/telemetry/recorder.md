# `harness/encre/telemetry/recorder.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.telemetry` |
| Size | 1082 lines |
| Tag | — |
| `__all__` | — |
| Source | [recorder.py](../../../harness/encre/telemetry/recorder.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolCallRecord` | class | `class ToolCallRecord` | Snapshot of a single tool invocation's timing and outcome. | PUBLIC |
| `PermissionDecisionRecord` | class | `class PermissionDecisionRecord` | One permission decision for a tool call. | PUBLIC |
| `TurnRecord` | class | `class TurnRecord` | Summary of one agent turn (a single LLM request/response cycle). | PUBLIC |
| `EncreTelemetry` | class | `class EncreTelemetry` | Per-session telemetry collector with encrypted JSONL persistence. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_usage_cache_stats`, `_compute_cost_usd`, `_redact_strings`

Secret redaction is centralized in `encre.safety.redact_text` (see `safety/_rules.py`); this module only applies it to persisted telemetry payloads.

## Classes

### `ToolCallRecord`

Visibility: **PUBLIC** · Snapshot of a single tool invocation's timing and outcome.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `latency_ms` | `float` | `` |
| `success` | `bool` | `` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `tokens_used` | `int` | `0` |
| `error_message` | `str` | `''` |

### `PermissionDecisionRecord`

Visibility: **PUBLIC** · One permission decision for a tool call.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `effect` | `str` | `` |
| `source` | `str` | `` |
| `matched_rule` | `str` | `''` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `TurnRecord`

Visibility: **PUBLIC** · Summary of one agent turn (a single LLM request/response cycle).

| Field | Type | Default |
|---|---|---|
| `turn_number` | `int` | `` |
| `event_count` | `int` | `` |
| `latency_ms` | `float` | `` |
| `compact_triggered` | `bool` | `False` |
| `token_usage` | `dict[str, int]` | `field(default_factory=dict)` |
| `model` | `str` | `''` |
| `channel` | `str` | `''` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `EncreTelemetry`

Visibility: **PUBLIC** · Per-session telemetry collector with encrypted JSONL persistence.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(enabled: bool=True, session_id: str='', parent_session_id: str='', otlp_config: Any=None) -> None` |  | PUBLIC |
| `_ensure_output` | `def _ensure_output() -> None` | Lazily create the telemetry output directory on first write. | INTERNAL |
| `_write_jsonl` | `def _write_jsonl(record: dict[str, Any]) -> None` | Serialize, redact, encrypt, and append one telemetry record. | INTERNAL |
| `add_redaction_count` | `def add_redaction_count(n: int) -> None` | Accumulate *n* out-of-band secret-redaction replacements. | PUBLIC |
| `record_tool_call` | `def record_tool_call(tool_name: str, latency_ms: float, success: bool=True, tokens_used: int=0, error_message: str='') -> None` | Record a single tool invocation with its latency and outcome. | PUBLIC |
| `record_permission_decision` | `def record_permission_decision(tool_name: str, effect: str, source: str, matched_rule: str='') -> None` | Record one permission decision for a tool call. | PUBLIC |
| `record_context_breakdown` | `def record_context_breakdown(sections: dict[str, int]) -> None` | Record the per-section token breakdown of a compiled context. | PUBLIC |
| `record_context_usage` | `def record_context_usage(usage: dict[str, Any]) -> None` | Record the per-request context-usage composition. | PUBLIC |
| `record_prompt_cache` | `def record_prompt_cache(report: dict[str, Any]) -> None` | Record one prompt-cache diagnostic report (`event: "prompt_cache"`) and keep it for `get_summary()`. | PUBLIC |
| `record_turn` | `def record_turn(turn_number: int, event_count: int, latency_ms: float, compact_triggered: bool=False, token_usage: dict[str, int] \| None=None, model: str='', channel: str='') -> None` | Record one completed agent turn with latency, tokens, and cost; a turn without a model inherits the session's last known model. | PUBLIC |
| `record_retry` | `def record_retry(attempt: int, error_type: str, error_detail: str, delay_s: float) -> None` | Record a backend retry event. | PUBLIC |
| `get_summary` | `def get_summary() -> dict[str, Any]` | Aggregate all in-memory records into a session summary dict. | PUBLIC |
| `flush` | `def flush() -> dict[str, Any]` | Write a final ``session_summary`` event and return the summary. | PUBLIC |
| `reset` | `def reset() -> None` | Clear all in-memory records (including `prompt_cache_reports`) and reset session-start time. | PUBLIC |
| `restore_session_cost_from_jsonl` | `def restore_session_cost_from_jsonl() -> float` | Recompute this session's cumulative cost from its JSONL log. | PUBLIC |
| `_cumulative_path` | `@staticmethod def _cumulative_path() -> str` | Return the absolute path to the cumulative counter JSON file. | INTERNAL |
| `_load_cumulative` | `@staticmethod def _load_cumulative() -> dict[str, Any]` | Load the persistent cumulative counter file, applying defaults; legacy files get `total_cache_input_tokens` seeded from recorded totals. | INTERNAL |
| `_save_cumulative` | `@staticmethod def _save_cumulative(data: dict[str, Any]) -> None` | Persist the cumulative counter dict to disk. | INTERNAL |
| `_update_cumulative_from_turn` | `def _update_cumulative_from_turn(token_usage: dict[str, int] \| None, model: str='', cost_usd: float=0.0) -> None` | Accumulate canonical prompt/cache token and cost counters for one turn in the persistent store. | INTERNAL |
| `_update_cumulative_from_tool_call` | `def _update_cumulative_from_tool_call(tool_name: str) -> None` | Increment the total tool-call counter and per-tool breakdown. | INTERNAL |
| `get_all_sessions_usage` | `@staticmethod def get_all_sessions_usage() -> dict[str, Any]` | Aggregate telemetry data across all sessions (totals, cumulative USD cost totals and per-model cost breakdown, model breakdown, per-turn `daily_usage` buckets by date/model/channel, session summaries whose model is the session's dominant non-empty model, and the global cache-hit rate clamped to [0, 1]); per-session cache fields and per-turn cache lists are not exposed. | PUBLIC |
| `_usage_cache_stats` | `def _usage_cache_stats(token_usage: dict[str, Any] \| None) -> dict[str, Any]` | Derive canonical input/output/total and cache-hit figures for one turn; reconciles legacy Anthropic-style records and legacy double-counted OpenAI-style cache aliases (halves a cache read above `input_tokens` when `total_tokens == input + output`). | INTERNAL |

