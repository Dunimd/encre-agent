# `harness/encre/backends/_openai_sse_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 79 lines |
| Tag | — |
| `__all__` | — |
| Source | [_openai_sse_common.py](../../../harness/encre/backends/_openai_sse_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `OPENAI_PROTOCOL_RESPONSES` | `'openai-responses'` |
| `OPENAI_PROTOCOL_CHAT` | `'openai-chat'` |
| `_OPENAI_PROTOCOLS` | `frozenset({OPENAI_PROTOCOL_RESPONSES, OPENAI_PROTOCOL_CHAT})` |
| `_REASONING_FIELD_NAMES` | `('reasoning_content', 'reasoning', 'reasoning_text', 'reasoning_output', 'think…` |
| `_OPENAI_MSG_FIELDS` | `{'system': frozenset({'role', 'content', 'name'}), 'user': frozenset({'role', '…` |
| `_OPENAI_TOOL_CALL_FIELDS` | `frozenset({'id', 'type', 'function'})` |
