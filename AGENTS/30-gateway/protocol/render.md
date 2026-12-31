# `core/encre_agent/protocol/render.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.protocol` |
| Size | 369 lines |
| Tag | — |
| `__all__` | renderer_session_messages, apply_live_stream_overlay |
| Source | [render.py](../../../core/encre_agent/protocol/render.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `renderer_session_messages` | function | `def renderer_session_messages(session: Any, start: int=0, stop: int \| None=None) -> list[dict[str, Any]]` | Return the session's visible history for a renderer. | EXPOSED |
| `apply_live_stream_overlay` | function | `def apply_live_stream_overlay(messages: list[dict[str, Any]], *, session_id: str, pending_text: str="", pending_thinking: str="") -> list[dict[str, Any]]` | Display-only overlay attaching the loop's uncommitted streaming text/thinking onto the current assistant bubble for resume. | EXPOSED |

## Projection contract

`renderer_session_messages` emits compaction exclusively as canonical
`compact_notice` entries: persisted UI notices are spliced after their anchor
entry, while legacy summary/boundary messages are stripped of text and projected
as the same `compact_notice` role (no separate `compact_marker` wire role).
Retired `model_switch` records and synthetic user plumbing are dropped. A
missing-anchor notice is only timestamp-spliced when its `seq` lies inside the
sliced window, so tail-first history pages never duplicate earlier notices.
Each notice also carries `anchor_message_id` and `anchor_segment_index`
(resolved at persistence time by `compact_notice_position`) so the renderer
splices it at the intra-assistant segment boundary instead of after the whole
merged assistant message. `apply_live_stream_overlay` layers uncommitted loop
stream buffers onto a projected resume transcript without mutating session
messages.

## Internal-only symbols

Do not import these across components: `_splice_ui_notices`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `renderer_session_messages` | `def renderer_session_messages(session: Any, start: int=0, stop: int \| None=None) -> list[dict[str, Any]]` | Return the session's visible history for a renderer. | EXPOSED |
| `_splice_ui_notices` | `def _splice_ui_notices(session: Any, result: list[dict[str, Any]], entry_seqs: list[int]) -> None` | Insert persisted UI notices into a projected renderer stream in place. | INTERNAL |
