# `harness/encre/utils/text.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 126 lines |
| Tag | — |
| `__all__` | — |
| Source | [text.py](../../../harness/encre/utils/text.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `truncate_ellipsis` | function | `def truncate_ellipsis(text: str, max_len: int) -> str` | Truncate *text* so the RESULT is at most *max_len* characters. | PUBLIC |
| `iter_json_objects` | function | `def iter_json_objects(text: str) -> Iterator[str]` | Yield balanced-brace ``{...}`` substrings found in *text*. | PUBLIC |
| `extract_json_object` | function | `def extract_json_object(text: str) -> dict[str, Any] \| None` | Parse the first valid JSON object in *text*, or return ``None``. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `truncate_ellipsis` | `def truncate_ellipsis(text: str, max_len: int) -> str` | Truncate *text* so the RESULT is at most *max_len* characters. | PUBLIC |
| `iter_json_objects` | `def iter_json_objects(text: str) -> Iterator[str]` | Yield balanced-brace ``{...}`` substrings found in *text*. | PUBLIC |
| `extract_json_object` | `def extract_json_object(text: str) -> dict[str, Any] \| None` | Parse the first valid JSON object in *text*, or return ``None``. | PUBLIC |
