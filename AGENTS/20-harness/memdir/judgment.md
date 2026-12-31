# `harness/encre/memdir/judgment.py`

**Purpose** — Significance judgment: the single entry point into memory.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 429 lines |
| Tag | — |
| `__all__` | REPLAY_SIGNIFICANCE_LO, Experience, MemoryCandidate, SignificanceJudge, looks_like_correction |
| Source | [judgment.py](../../../harness/encre/memdir/judgment.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `refresh_lexicon` | function | `def refresh_lexicon(texts: Any, assisted: Any=None) -> None` | Rebuild the statistical lexicon from the visible corpus. | PUBLIC |
| `Experience` | class | `class Experience` | One judged unit of experience produced during execution. | EXPOSED |
| `MemoryCandidate` | class | `class MemoryCandidate` | A judged experience that cleared the significance threshold. | EXPOSED |
| `SignificanceJudge` | class | `class SignificanceJudge` | Decides which experiences are meaningful enough to become memory. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_sync_lexicon_list`, `_lexicon_list`, `_lexicon_tokenize`, `_REEXPORTED_IMPORTS`

## Module constants

| Name | Value |
|---|---|
| `_MEMMATH_TOKENIZE` | `_native_bridge.memmath_tokenize` |
| `_MEMMATH_DF_ADD` | `_native_bridge.memmath_df_add` |
| `_MEMMATH_DF_REMOVE` | `_native_bridge.memmath_df_remove` |
| `_MEMMATH_INFO_DENSITY` | `_native_bridge.memmath_info_density` |
| `_MAX_MESSAGE_MEMORY` | `512` |
| `_MIN_CONTENT_CHARS` | `8` |
| `REPLAY_SIGNIFICANCE_LO` | `0.35` |
| `_LEXICON_MAX_GRAM` | `3` |
| `_LEXICON_STAT_GRAM` | `4` |
| `_LEXICON_MIN_FREQ` | `2` |
| `_LEXICON_MIN_PMI` | `3.0` |
| `_LEXICON_MIN_INDEPENDENCE` | `0.1` |
| `_CJK_RUN_RE` | `re.compile('[\\u4e00-\\u9fff]+')` |
| `_MAX_CANDIDATE_CHARS` | `2000` |

## Classes

### `Experience`

Visibility: **EXPOSED** · One judged unit of experience produced during execution.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `content` | `str` | `` |
| `session_id` | `str` | `''` |
| `refs` | `list[str]` | `field(default_factory=list)` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `ts` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> Experience` | Build an :class:`Experience` from a dict (see :meth:`to_dict`). | PUBLIC |

### `MemoryCandidate`

Visibility: **EXPOSED** · A judged experience that cleared the significance threshold.

| Field | Type | Default |
|---|---|---|
| `content` | `str` | `` |
| `significance` | `float` | `` |
| `confidence` | `float \| None` | `None` (starts at the provisional floor) |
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

### `SignificanceJudge`

Visibility: **EXPOSED** · Decides which experiences are meaningful enough to become memory.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `weights` | `@property def weights() -> dict[str, float]` | A copy of the effective per-signal weights. | PUBLIC |
| `set_threshold` | `def set_threshold(threshold: float) -> None` | Update the significance threshold at runtime. | PUBLIC |
| `judge` | `def judge(experience: Experience) -> MemoryCandidate \| None` | Evaluate one experience and return a candidate, or ``None``. | PUBLIC |
| `judge_batch` | `def judge_batch(experiences: Any) -> list[MemoryCandidate]` | Judge an iterable of experiences, dropping the ``None`` results. | PUBLIC |
| `record` | `def record(experience: Experience) -> None` | Record an experience's content for repetition detection. | PUBLIC |
| `_correction_detail` | `@staticmethod def _correction_detail(experience: Experience, lowered: str, meta: dict[str, Any]) -> str` |  | INTERNAL |
| `_association_score` | `def _association_score(_experience: Experience, text: str) -> float` | Score overlap with existing memory through associative recall. | INTERNAL |
| `attach` | `def attach(bus: Any) -> None` | Subscribe to ``bus`` and judge experiences as events arrive. | PUBLIC |
| `publish_candidate` | `def publish_candidate(bus: Any, candidate: MemoryCandidate) -> Any` | Publish a candidate on ``bus`` as a ``"memory_candidate"`` event. | PUBLIC |
| `schedule_judgment` | `def schedule_judgment(experiences: Any, bus: Any) -> asyncio.Task \| None` | Judge ``experiences`` off the critical path and publish candidates. | PUBLIC |
| `experience_from_event` | `@staticmethod def experience_from_event(event: Any) -> Experience \| None` | Convert a ledger event into an :class:`Experience`. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `refresh_lexicon` | `def refresh_lexicon(texts: Any, assisted: Any=None) -> None` | Rebuild the statistical lexicon from the visible corpus. | PUBLIC |
