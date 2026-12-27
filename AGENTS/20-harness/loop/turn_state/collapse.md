# `harness/encre/loop/turn_state/collapse.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 83 lines |
| Tag | — |
| `__all__` | — |
| Source | [collapse.py](../../../../harness/encre/loop/turn_state/collapse.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `collapse_old_tool_outputs` | function | `def collapse_old_tool_outputs(messages: list[dict[str, Any]], keep_recent: int=COLLAPSE_KEEP_RECENT_TOOL_RESULTS, min_chars: int=COLLAPSE_MIN_RESULT_CHARS) -> list[dict[str, Any]]` | Collapse old tool-result messages into one-line stubs. | PUBLIC |
| `count_collapsed` | function | `def count_collapsed(messages: list[dict[str, Any]]) -> int` | Return how many messages in *messages* were collapsed to stubs. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `COLLAPSE_KEEP_RECENT_TOOL_RESULTS` | `8` |
| `COLLAPSE_MIN_RESULT_CHARS` | `200` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `collapse_old_tool_outputs` | `def collapse_old_tool_outputs(messages: list[dict[str, Any]], keep_recent: int=COLLAPSE_KEEP_RECENT_TOOL_RESULTS, min_chars: int=COLLAPSE_MIN_RESULT_CHARS) -> list[dict[str, Any]]` | Collapse old tool-result messages into one-line stubs. | PUBLIC |
| `count_collapsed` | `def count_collapsed(messages: list[dict[str, Any]]) -> int` | Return how many messages in *messages* were collapsed to stubs. | PUBLIC |
