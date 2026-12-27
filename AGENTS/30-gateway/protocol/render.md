# `core/encre_agent/protocol/render.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.protocol` |
| Size | 240 lines |
| Tag | — |
| `__all__` | renderer_session_messages |
| Source | [render.py](../../../core/encre_agent/protocol/render.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `renderer_session_messages` | function | `def renderer_session_messages(session: Any, start: int=0, stop: int \| None=None) -> list[dict[str, Any]]` | Return the session's visible history for a renderer. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_splice_ui_notices`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `renderer_session_messages` | `def renderer_session_messages(session: Any, start: int=0, stop: int \| None=None) -> list[dict[str, Any]]` | Return the session's visible history for a renderer. | EXPOSED |
| `_splice_ui_notices` | `def _splice_ui_notices(session: Any, result: list[dict[str, Any]], entry_seqs: list[int]) -> None` | Insert persisted UI notices into a projected renderer stream in place. | INTERNAL |
