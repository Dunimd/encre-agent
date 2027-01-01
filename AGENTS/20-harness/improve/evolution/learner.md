# `harness/encre/improve/evolution/learner.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 451 lines |
| Tag | — |
| `__all__` | — |
| Source | [learner.py](../../../../harness/encre/improve/evolution/learner.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SuccessRecord` | class | `class SuccessRecord` | A proven successful tool invocation, keyed by intent and params. | PUBLIC |
| `ErrorRecord` | class | `class ErrorRecord` | A past tool failure together with the correction that fixed it. | PUBLIC |
| `EncreEvolutionLearner` | class | `class EncreEvolutionLearner` | Learns from past tool successes and failures. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_extract_signature`, `_serialize_params`, `_token_similarity`

## Classes

### `SuccessRecord`

Visibility: **PUBLIC** · A proven successful tool invocation, keyed by intent and params.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `intent_signature` | `str` | `` |
| `param_pattern` | `str` | `` |
| `outcome` | `str` | `` |
| `latency_ms` | `float` | `0.0` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `reuse_count` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the record to a plain dictionary for persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> SuccessRecord` | Reconstruct a record from a dictionary produced by :meth:`to_dict`. | PUBLIC |

### `ErrorRecord`

Visibility: **PUBLIC** · A past tool failure together with the correction that fixed it.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `error_type` | `str` | `` |
| `error_context` | `str` | `` |
| `correction` | `str` | `` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `trigger_count` | `int` | `0` |
| `resolved` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the record to a plain dictionary for persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ErrorRecord` | Reconstruct a record from a dictionary produced by :meth:`to_dict`. | PUBLIC |

### `EncreEvolutionLearner`

Visibility: **PUBLIC** · Learns from past tool successes and failures.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(storage_path: str \| None=None) -> None` | Initialise the learner and resolve where state is persisted. | PUBLIC |
| `record_success` | `def record_success(tool_name: str, intent: str, params: dict[str, Any], outcome: str, latency_ms: float=0.0) -> None` | Record a successful tool use, merging with a similar past one. | PUBLIC |
| `record_error` | `def record_error(tool_name: str, error_type: str, context: str, correction: str) -> None` | Record a tool error, merging with a similar past one. | PUBLIC |
| `mark_error_resolved` | `def mark_error_resolved(tool_name: str, context: str) -> None` | Mark the most similar open error for this tool as resolved. | PUBLIC |
| `record_correction` | `def record_correction(tool_name: str, error_context: str, correction: str) -> None` | Update the most recent matching open error with the fix that worked. | PUBLIC |
| `get_guidance` | `def get_guidance(tool_name: str, context: str) -> str` | Build a guidance string of past mistakes and proven approaches. | PUBLIC |
| `get_tool_best_params` | `def get_tool_best_params(tool_name: str, intent: str) -> dict[str, Any] \| None` | Return the best-known params for a tool/intent, or ``None``. | PUBLIC |
| `get_statistics` | `def get_statistics() -> dict[str, Any]` | Return aggregate counts and per-tool success/error rankings. | PUBLIC |
| `_get_relevant_errors` | `def _get_relevant_errors(tool_name: str, context: str) -> list[str]` | Return the most relevant open errors for this tool/context. | INTERNAL |
| `_get_relevant_successes` | `def _get_relevant_successes(tool_name: str, context: str) -> list[str]` | Return the most relevant past successes for this tool/context. | INTERNAL |
| `_find_similar_success` | `def _find_similar_success(tool_name: str, sig: str, params: str) -> int` | Index lookup for an existing success matching sig + params. | INTERNAL |
| `_find_similar_error` | `def _find_similar_error(tool_name: str, error_type: str, context: str) -> int` | Index lookup for an existing error matching type + context. | INTERNAL |
| `_prune_records` | `@staticmethod def _prune_records(records: list[Any], limit: int, count_attr: str) -> list[Any]` | Drop the least-used / oldest records beyond *limit*. | INTERNAL |
| `_rebuild_index` | `@staticmethod def _rebuild_index(records: list[Any], index: dict[str, list[int]]) -> None` | Rebuild one per-tool record index from scratch. | INTERNAL |
| `_prune_successes` | `def _prune_successes() -> None` | Drop the least-reused / oldest successes beyond the cap. | INTERNAL |
| `_prune_errors` | `def _prune_errors() -> None` | Drop the least-triggered / oldest errors beyond the cap. | INTERNAL |
| `_top_tools` | `@staticmethod def _top_tools(index: dict[str, list[int]], n: int) -> list[dict[str, Any]]` | Return the ``n`` tools with the most recorded entries. | INTERNAL |
| `save` | `def save() -> None` | Persist successes and errors (encrypted when available). | PUBLIC |
| `load` | `def load() -> bool` | Load persisted state; returns ``True`` on success. | PUBLIC |
| `reset` | `def reset() -> None` | Clear all in-memory records and indexes. | PUBLIC |

