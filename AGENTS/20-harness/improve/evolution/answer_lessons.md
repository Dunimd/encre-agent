# `harness/encre/improve/evolution/answer_lessons.py`

**Purpose** — Answer-level lessons from rejected-then-accepted replies.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 494 lines |
| Tag | — |
| `__all__` | AnswerLesson, AnswerLessonStore, PendingRejection, fingerprint_request |
| Source | [answer_lessons.py](../../../../harness/encre/improve/evolution/answer_lessons.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `fingerprint_request` | function | `def fingerprint_request(request_text: str) -> str` | Stable fingerprint of a user request, used to pair answers. | EXPOSED |
| `describe_difference` | function | `def describe_difference(rejected: str, accepted: str) -> str` | Describe, without a model, how the accepted answer differs. | PUBLIC |
| `PendingRejection` | class | `class PendingRejection` | A rejected answer still waiting for the accepted counterpart. | EXPOSED |
| `AnswerLesson` | class | `class AnswerLesson` | A rejected/accepted pair plus the attribution counters it accrues. | EXPOSED |
| `AnswerLessonStore` | class | `class AnswerLessonStore` | Bounded store of rejected/accepted answer pairs with attribution. | EXPOSED |
| `get_shared_lesson_store` | function | `def get_shared_lesson_store() -> AnswerLessonStore` | Return the process-wide :class:`AnswerLessonStore`. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_WORD_RE`, `_STOPWORDS`, `_excerpt`, `_terms`

## Module constants

| Name | Value |
|---|---|
| `MAX_PENDING` | `64` |
| `MAX_LESSONS` | `256` |
| `EXCERPT_CHARS` | `500` |
| `_WORD_RE` | `re.compile('[A-Za-z_][A-Za-z0-9_]{2,}')` |
| `_STOPWORDS` | `frozenset({'the', 'and', 'for', 'with', 'that', 'this', 'from', 'you', 'your', 'are', 'was', 'were', 'have', 'has', 'had…` |

## Classes

### `PendingRejection`

Visibility: **EXPOSED** · A rejected answer still waiting for the accepted counterpart.

| Field | Type | Default |
|---|---|---|
| `fingerprint` | `str` | `` |
| `request_excerpt` | `str` | `` |
| `rejected_excerpt` | `str` | `` |
| `rejected_at` | `float` | `0.0` |
| `source` | `str` | `''` |

### `AnswerLesson`

Visibility: **EXPOSED** · A rejected/accepted pair plus the attribution counters it accrues.

| Field | Type | Default |
|---|---|---|
| `fingerprint` | `str` | `` |
| `request_excerpt` | `str` | `` |
| `rejected_excerpt` | `str` | `` |
| `accepted_excerpt` | `str` | `` |
| `difference` | `str` | `` |
| `created_at` | `float` | `0.0` |
| `applications` | `int` | `0` |
| `wins` | `int` | `0` |
| `losses` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `score` | `@property def score() -> float` | Laplace-smoothed success rate, so an unused lesson sits at 0.5. | PUBLIC |
| `is_stale` | `@property def is_stale() -> bool` | Whether the lesson has enough evidence and no longer helps. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise for persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> 'AnswerLesson'` | Rebuild a lesson from its stored dict. | PUBLIC |

### `AnswerLessonStore`

Visibility: **EXPOSED** · Bounded store of rejected/accepted answer pairs with attribution.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(path: Path \| str \| None=None) -> None` | Initialise the store. | PUBLIC |
| `record_rejection` | `def record_rejection(request_text: str, rejected_text: str, *, source: str='') -> PendingRejection \| None` | Record that *rejected_text* was rolled back for *request_text*. | PUBLIC |
| `note_accepted_answer` | `def note_accepted_answer(request_text: str, accepted_text: str) -> AnswerLesson \| None` | Pair a surviving answer with a pending rejection. | PUBLIC |
| `live_lessons` | `def live_lessons() -> list[AnswerLesson]` | Lessons that have not gone stale, best-scoring first. | PUBLIC |
| `lessons_for` | `def lessons_for(request_text: str) -> list[AnswerLesson]` | Lessons whose request fingerprint matches *request_text* exactly. | PUBLIC |
| `guidance_for` | `def guidance_for(request_text: str, limit: int=3) -> str` | Build the prompt block describing past rejected-vs-accepted pairs. | PUBLIC |
| `stats` | `def stats() -> dict[str, Any]` | Summarise the store for status views. | PUBLIC |
| `load` | `def load() -> None` | Load pending rejections and lessons from :attr:`_path`, if set. | PUBLIC |
| `_save` | `def _save() -> None` | Persist to :attr:`_path` when one is configured (best effort). | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `fingerprint_request` | `def fingerprint_request(request_text: str) -> str` | Stable fingerprint of a user request, used to pair answers. | EXPOSED |
| `describe_difference` | `def describe_difference(rejected: str, accepted: str) -> str` | Describe, without a model, how the accepted answer differs. | PUBLIC |
| `get_shared_lesson_store` | `def get_shared_lesson_store() -> AnswerLessonStore` | Return the process-wide :class:`AnswerLessonStore`, persisted at `memory/evolution/answer_lessons.json` (lessons survive restarts). | PUBLIC |
