# `harness/encre/backends/_google_part3.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 80 lines |
| Tag | — |
| `__all__` | — |
| Source | [_google_part3.py](../../../harness/encre/backends/_google_part3.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_GoogleBackend_Part3`

## Classes

### `_GoogleBackend_Part3`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_realtime_session` | `async def create_realtime_session(config=None, extra_params: dict[str, Any] \| None=None)` | Open a Gemini Live realtime session. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(session) -> None` |  | PUBLIC |
| `supports_grounding` | `def supports_grounding() -> bool` | Gemini models support Google Search grounding. | PUBLIC |
