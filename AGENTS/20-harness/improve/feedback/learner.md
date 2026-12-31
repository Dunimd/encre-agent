# `harness/encre/improve/feedback/learner.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.feedback` |
| Size | 323 lines |
| Tag | — |
| `__all__` | — |
| Source | [learner.py](../../../../harness/encre/improve/feedback/learner.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CorrectionRecord` | class | `class CorrectionRecord` | A user-supplied correction for a specific tool error. | PUBLIC |
| `EncreFeedbackLearner` | class | `class EncreFeedbackLearner` | Remembers user corrections and recalls them when a tool fails again. | PUBLIC |
| `cut_str` | function | `def cut_str(s: str, max_len: int) -> str` | Truncate a string to ``max_len`` characters with an ellipsis. | PUBLIC |
| `get_shared_feedback_learner` | function | `def get_shared_feedback_learner() -> EncreFeedbackLearner` | Process-wide learner persisted at `memory/evolution/feedback_corrections.json`; the agent default when no learner is injected. | PUBLIC |

## Classes

### `CorrectionRecord`

Visibility: **PUBLIC** · A user-supplied correction for a specific tool error.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `error_type` | `str` | `` |
| `error_context` | `str` | `` |
| `user_correction` | `str` | `` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `trigger_count` | `int` | `0` |
| `missed_count` | `int` | `0` |
| `stale` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict` | Serialise the record to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict) -> CorrectionRecord` | Reconstruct a record from a dictionary produced by :meth:`to_dict`. | PUBLIC |

### `EncreFeedbackLearner`

Visibility: **PUBLIC** · Remembers user corrections and recalls them when a tool fails again.

| Field | Type | Default |
|---|---|---|
| `MAX_RECORDS` | `int` | `100` |
| `STALE_THRESHOLD` | `int` | `5` |
| `REMOVE_THRESHOLD` | `int` | `10` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(storage_path: str \| None=None) -> None` | Initialise the record list and resolve the storage path. | PUBLIC |
| `record_correction` | `def record_correction(tool_name: str, error_type: str, error_context: str, user_correction: str) -> None` | Record a user correction, merging with a similar past record. | PUBLIC |
| `_find_similar` | `def _find_similar(tool_name: str, error_type: str, context: str) -> int` | Index lookup for a non-stale record matching type + context. | INTERNAL |
| `_context_similarity` | `def _context_similarity(a: str, b: str) -> float` | Jaccard similarity of context tokens, with a length bonus. | INTERNAL |
| `get_relevant_feedback` | `def get_relevant_feedback(tool_name: str, context: str) -> str` | Return the most relevant past corrections for this tool/context. | PUBLIC |
| `_apply_decay` | `def _apply_decay() -> None` | Age records; mark them stale after 30 days + threshold misses. | INTERNAL |
| `_cleanup_stale` | `def _cleanup_stale() -> None` | Drop stale records once enough have accumulated. | INTERNAL |
| `_rebuild_index` | `def _rebuild_index() -> None` | Rebuild the per-tool index of records from scratch. | INTERNAL |
| `_prune` | `def _prune() -> None` | Apply decay then drop the least-triggering records past the cap. | INTERNAL |
| `save` | `def save() -> None` | Persist records to disk, encrypted (applying decay first). | PUBLIC |
| `load` | `def load() -> bool` | Load persisted records; returns ``True`` on success. | PUBLIC |
| `reset` | `def reset() -> None` | Clear all records and the tool index. | PUBLIC |
| `record_count` | `@property def record_count() -> int` | Total number of stored records (incl. stale). | PUBLIC |
| `iter_records` | `def iter_records() -> list[CorrectionRecord]` | Return a snapshot of every stored correction record. | PUBLIC |
| `active_count` | `@property def active_count() -> int` | Number of non-stale (still-relevant) records. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `cut_str` | `def cut_str(s: str, max_len: int) -> str` | Truncate a string to ``max_len`` characters with an ellipsis. | PUBLIC |
