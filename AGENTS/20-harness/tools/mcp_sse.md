# `harness/encre/tools/mcp_sse.py`

**Purpose** — Incremental Server-Sent Events (SSE) block decoder for Streamable HTTP.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 74 lines |
| Tag | — |
| `__all__` | — |
| Source | [mcp_sse.py](../../../harness/encre/tools/mcp_sse.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPSSEDecoder` | class | `class MCPSSEDecoder` | Stateful SSE event decoder; feed lines and collect completed data payloads. | PUBLIC |

## Classes

### `MCPSSEDecoder`

Visibility: **PUBLIC** · Stateful SSE event decoder; feed lines and collect completed data payloads.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(last_event_id: str \| None=None) -> None` |  | INTERNAL |
| `feed_line` | `def feed_line(raw_line: str) -> list[str]` | Feed one line (without line ending); return dispatched event data strings. | PUBLIC |
| `flush` | `def flush() -> list[str]` | Flush any unterminated trailing event at end of stream. | PUBLIC |
| `_dispatch` | `def _dispatch() -> list[str]` |  | INTERNAL |
