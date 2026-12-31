# `harness/encre/backends/stream_adapter.py`

**Purpose** — Unified SSE (Server-Sent Events) stream adapter shared by LLM backends.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 228 lines |
| Tag | — |
| `__all__` | — |
| Source | [stream_adapter.py](../../../harness/encre/backends/stream_adapter.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StopStream` | class | `class StopStream` | Control-flow signal: stop consuming the SSE stream immediately. | PUBLIC |
| `SSEStreamAdapter` | class | `class SSEStreamAdapter` | Reusable SSE frame driver parameterised by a provider frame mapper. | PUBLIC |

## Classes

### `StopStream` (Exception)

Visibility: **PUBLIC** · Control-flow signal: stop consuming the SSE stream immediately.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(events: list[BackendEvent] \| None=None) -> None` | Store the events to deliver before stopping. | PUBLIC |

### `SSEStreamAdapter`

Visibility: **PUBLIC** · Reusable SSE frame driver parameterised by a provider frame mapper.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(response: httpx.Response, map_frame: FrameMapper, on_stream_end: StreamEndHook, *, on_first_line: Callable[[], None] \| None=None, paired_events: bool=False, strict_json: bool=False, done_sentinel: str \| None=DONE_SENTINEL) -> None` | Wire the driver to a streaming response. | PUBLIC |
| `_iter_frames` | `async def _iter_frames() -> AsyncGenerator[tuple[str, dict[str, Any]]]` | Yield ``(event_type, frame)`` pairs parsed from the SSE stream. | INTERNAL |
| `events` | `async def events() -> AsyncGenerator[BackendEvent]` | Consume the SSE stream and yield the mapped backend events. | PUBLIC |
