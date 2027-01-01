# `harness/encre/memdir/_judgment_signals.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 595 lines |
| Tag | — |
| `__all__` | — |
| Source | [_judgment_signals.py](../../../harness/encre/memdir/_judgment_signals.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Experience` | class | `class Experience` | One judged unit of experience produced during execution. | PUBLIC |
| `MemoryCandidate` | class | `class MemoryCandidate` | A judged experience that cleared the significance threshold. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_fingerprint`, `_canonical_content`, `_df_update`, `_df_prune`, `_SignificanceSignalsMixin`

## Classes

### `Experience`

Visibility: **PUBLIC** · One judged unit of experience produced during execution.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | ```` |
| `content` | `str` | ```` |
| `session_id` | `str` | `''` |
| `refs` | `list[str]` | `field(default_factory=list)` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `ts` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> Experience` | Build an :class:`Experience` from a dict (see :meth:`to_dict`). | PUBLIC |

### `MemoryCandidate`

Visibility: **PUBLIC** · A judged experience that cleared the significance threshold.

| Field | Type | Default |
|---|---|---|
| `content` | `str` | ```` |
| `significance` | `float` | ```` |
| `confidence` | `float \| None` | `None` |
| `reasons` | `list[str]` | `field(default_factory=list)` |
| `source_refs` | `list[str]` | `field(default_factory=list)` |
| `suggested_type` | `str` | `'episode'` |
| `session_id` | `str` | `''` |
| `created_at` | `float` | `field(default_factory=time.time)` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> MemoryCandidate` | Build a :class:`MemoryCandidate` from a dict (see :meth:`to_dict`). | PUBLIC |

### `_SignificanceSignalsMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(*, threshold: float=0.5, recall_engine: Any=None, verifier: Any=None, memory_system: Any=None, weights: dict[str, float] \| None=None, replay_sink: Any=None) -> None` |  | INTERNAL |
| `weights` | `@property def weights() -> dict[str, float]` | A copy of the effective per-signal weights. | PUBLIC |
| `set_threshold` | `def set_threshold(threshold: float) -> None` | Update the significance threshold at runtime. | PUBLIC |
| `judge` | `def judge(experience: Experience) -> MemoryCandidate \| None` | Evaluate one experience and return a candidate, or ``None``. | PUBLIC |
| `judge_batch` | `def judge_batch(experiences: Any) -> list[MemoryCandidate]` | Judge an iterable of experiences, dropping the ``None`` results. | PUBLIC |
| `record` | `def record(experience: Experience) -> None` | Record an experience's content for repetition detection. | PUBLIC |
| `_maybe_replay` | `def _maybe_replay(experience: Experience) -> None` | Hand a rejected edge-band user message to the arbitration funnel. | INTERNAL |
| `_assertion_score` | `def _assertion_score(tokens: list[str]) -> float` | Paraphrase overlap with prior user messages (cosine, no lexicon). | INTERNAL |
| `_entity_focus_score` | `def _entity_focus_score(tokens: list[str]) -> float` | Recurring-token signal from the message history's DF table. | INTERNAL |
| `_novelty_score` | `def _novelty_score(tokens: list[str]) -> float` | Information density: mean self-information of the message tokens. | INTERNAL |
| `_remember_message` | `def _remember_message(tokens: list[str]) -> None` | Fold one message into the rolling distributional history. | INTERNAL |
| `_score` | `def _score(experience: Experience) -> tuple[dict[str, float], dict[str, str]]` | Return ``({signal: score}, {signal: explanation})`` for one experience. | INTERNAL |
| `_aggregate` | `def _aggregate(scores: dict[str, float]) -> float` | Noisy-OR the weighted signal scores into ``[0, 1]``. | INTERNAL |
| `_correction_score` | `def _correction_score(experience: Experience, lowered: str, meta: dict[str, Any]) -> float` | Score explicit user correction/constraint, 0.0 when absent. | INTERNAL |
| `_from_feedback_learner` | `@staticmethod def _from_feedback_learner(meta: dict[str, Any]) -> bool` | Whether metadata marks this experience as a learned correction. | INTERNAL |
| `_emphasis_score` | `@staticmethod def _emphasis_score(experience: Experience, lowered: str, meta: dict[str, Any]) -> float` | Score explicit emphasis markers, 0.0 when absent. | INTERNAL |
| `_repetition_score` | `def _repetition_score(experience: Experience, text: str) -> float` | Score in-session repetition of an experience's content. | INTERNAL |
| `_occurrences` | `def _occurrences(experience: Experience, text: str) -> int` | Return the total occurrence count of ``text`` including this one. | INTERNAL |
| `_error_score` | `def _error_score(experience: Experience, lowered: str, meta: dict[str, Any]) -> float` | Score tool failures, exceptions, and surprising outcomes. | INTERNAL |
| `_meta_error` | `@staticmethod def _meta_error(meta: dict[str, Any]) -> bool` | Whether metadata indicates a failure. | INTERNAL |

