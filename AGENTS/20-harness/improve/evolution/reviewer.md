# `harness/encre/improve/evolution/reviewer.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 136 lines |
| Tag | — |
| `__all__` | — |
| Source | [reviewer.py](../../../../harness/encre/improve/evolution/reviewer.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ReviewSuggestion` | class | `class ReviewSuggestion` | A concrete improvement suggested by the background reviewer. | PUBLIC |
| `BackgroundReviewer` | class | `class BackgroundReviewer` | Periodically reviews recent conversation turns in the background. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_format_recent_turns`, `_parse_suggestions`

## Classes

### `ReviewSuggestion`

Visibility: **PUBLIC** · A concrete improvement suggested by the background reviewer.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `description` | `str` | `` |
| `reference` | `str` | `''` |

### `BackgroundReviewer`

Visibility: **PUBLIC** · Periodically reviews recent conversation turns in the background.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(review_fn: Callable[[str], str] \| None=None, suggestions_callback: Callable[[list[ReviewSuggestion]], None] \| None=None, review_interval: int=10, enabled: bool=True, recent_turn_count: int=8) -> None` |  | PUBLIC |
| `on_turn_end` | `async def on_turn_end(loop: Any) -> None` | Turn-end hook invoked by the loop (fire-and-forget). | PUBLIC |
| `maybe_review` | `async def maybe_review(messages: list[dict[str, Any]]) -> None` | Kick off a background review when the turn interval is reached. | PUBLIC |
| `_run_review` | `async def _run_review(messages: list[dict[str, Any]]) -> None` |  | INTERNAL |

