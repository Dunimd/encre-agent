# `harness/encre/utils/text.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 170 lines |
| Tag | — |
| `__all__` | — |
| Source | [text.py](../../../harness/encre/utils/text.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `utf16_len` | function | `def utf16_len(text: str) -> int` | Count UTF-16 code units (vendor message-length unit). | PUBLIC |
| `prefix_within_utf16_limit` | function | `def prefix_within_utf16_limit(text: str, limit: int) -> str` | Return the longest prefix of *text* within *limit* UTF-16 code units. | PUBLIC |
| `truncate_ellipsis` | function | `def truncate_ellipsis(text: str, max_len: int) -> str` | Truncate *text* so the RESULT is at most *max_len* characters. | PUBLIC |
| `iter_json_objects` | function | `def iter_json_objects(text: str) -> Iterator[str]` | Yield balanced-brace ``{...}`` substrings found in *text*. | PUBLIC |
| `extract_json_object` | function | `def extract_json_object(text: str) -> dict[str, Any] \| None` | Parse the first valid JSON object in *text*, or return ``None``. | PUBLIC |
| `DATA_BEGIN_MARKER` | constant | — | Opening fence marker placed before flagged tool output (shared by safety screening and machine-side unwrapping). | PUBLIC |
| `DATA_END_MARKER` | constant | — | Closing fence marker placed after flagged tool output. | PUBLIC |
| `unwrap_tool_output` | function | `def unwrap_tool_output(output: str) -> str` | Return the raw payload behind `screen_tool_output`'s data fence; non-fenced text is returned unchanged. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `utf16_len` | `def utf16_len(text: str) -> int` | Count UTF-16 code units (vendor message-length unit). | PUBLIC |
| `prefix_within_utf16_limit` | `def prefix_within_utf16_limit(text: str, limit: int) -> str` | Return the longest prefix of *text* within *limit* UTF-16 code units. | PUBLIC |
| `truncate_ellipsis` | `def truncate_ellipsis(text: str, max_len: int) -> str` | Truncate *text* so the RESULT is at most *max_len* characters. | PUBLIC |
| `iter_json_objects` | `def iter_json_objects(text: str) -> Iterator[str]` | Yield balanced-brace ``{...}`` substrings found in *text*. | PUBLIC |
| `extract_json_object` | `def extract_json_object(text: str) -> dict[str, Any] \| None` | Parse the first valid JSON object in *text*, or return ``None``. | PUBLIC |
