# `harness/encre/memdir/_judgment_publish.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 336 lines |
| Tag | — |
| `__all__` | — |
| Source | [_judgment_publish.py](../../../harness/encre/memdir/_judgment_publish.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `looks_like_correction` | function | `def looks_like_correction(text: str) -> bool` | Whether ``text`` reads as a correction or constraint from the user. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SignificancePublishMixin`, `_extract_content`, `_unwrap_event_payload`, `_matches`

## Classes

### `_SignificancePublishMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_error_detail` | `def _error_detail(experience: Experience, lowered: str, meta: dict[str, Any]) -> str` |  | INTERNAL |
| `_decision_score` | `def _decision_score(experience: Experience, lowered: str, meta: dict[str, Any]) -> float` | Score a goal-advancing decision or commitment. | INTERNAL |
| `_suggest_type` | `def _suggest_type(experience: Experience, scores: dict[str, float]) -> str` | Suggest a graph node kind from the fired signals and experience kind. | INTERNAL |
| `detach` | `def detach(bus: Any \| None=None) -> None` | Detach from one bus (or all attached buses) via SubscriptionRegistry. | PUBLIC |
| `_on_event` | `def _on_event(event: Any) -> None` | Bus observer: judge one event and publish significant candidates. | INTERNAL |
| `publish_candidate` | `def publish_candidate(bus: Any, candidate: MemoryCandidate) -> Any` | Publish a candidate on ``bus`` as a ``"memory_candidate"`` event. | PUBLIC |
| `schedule_judgment` | `def schedule_judgment(experiences: Any, bus: Any) -> asyncio.Task \| None` | Judge ``experiences`` off the critical path and publish candidates. | PUBLIC |
| `_judge_and_publish` | `async def _judge_and_publish(experiences: list[Experience], bus: Any) -> None` | Background worker for :meth:`schedule_judgment`. | INTERNAL |
| `experience_from_event` | `@staticmethod def experience_from_event(event: Any) -> Experience \| None` | Convert a ledger event into an :class:`Experience`. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `looks_like_correction` | `def looks_like_correction(text: str) -> bool` | Whether ``text`` reads as a correction or constraint from the user. | PUBLIC |
