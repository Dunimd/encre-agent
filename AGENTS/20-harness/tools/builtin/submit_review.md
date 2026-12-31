# `harness/encre/tools/builtin/submit_review.py`

**Purpose** — Submit Review Tool — hands finished artifact files to the user for approval. Available in any mode: spec mode uses it to gate the five-file specification package (writes stay blocked until approval), while normal and goal modes use it to show a review card without first entering spec mode.

| Field | Value |
|---|---|
| Package | `encre.tools.builtin` |
| Size | 108 lines |
| Tag | — |
| `__all__` | — |
| Source | [submit_review.py](../../../../harness/encre/tools/builtin/submit_review.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_submit_review_execute`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_submit_review_execute` | `async def _submit_review_execute(**kwargs: Any) -> str` |  | INTERNAL |
