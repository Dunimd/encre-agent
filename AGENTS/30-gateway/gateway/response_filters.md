# `core/encre_agent/gateway/response_filters.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 136 lines |
| Tag | — |
| `__all__` | — |
| Source | [response_filters.py](../../../core/encre_agent/gateway/response_filters.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_intentional_silence_response` | function | `def is_intentional_silence_response(content: str \| None) -> bool` | Return ``True`` when the response is only a silence narration token. | PUBLIC |
| `is_partial_silence_marker` | function | `def is_partial_silence_marker(text: str) -> bool` | Return ``True`` when *text* contains an inline silence marker. | PUBLIC |
| `strip_silence_markers` | function | `def strip_silence_markers(text: str) -> str` | Remove inline silence markers from *text* and trim the result. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_SILENCE_RE` | `re.compile('^[\\s*_~`]*\\(?\\s*(silent\|silence\|no\\s+response\|no\\s+reply)\\s*\\.?\\)?[\\s*_~`]*$\|^[\\s*_~`]*[\\U000…` \|
| `_PARTIAL_SILENCE_RE` | `re.compile('\\(silent\\)\|\\(silence\\)\|\\(no response\\)', re.IGNORECASE)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_intentional_silence_response` | `def is_intentional_silence_response(content: str \| None) -> bool` | Return ``True`` when the response is only a silence narration token. | PUBLIC |
| `is_partial_silence_marker` | `def is_partial_silence_marker(text: str) -> bool` | Return ``True`` when *text* contains an inline silence marker. | PUBLIC |
| `strip_silence_markers` | `def strip_silence_markers(text: str) -> str` | Remove inline silence markers from *text* and trim the result. | PUBLIC |
