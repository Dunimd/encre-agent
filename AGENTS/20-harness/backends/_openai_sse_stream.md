# `harness/encre/backends/_openai_sse_stream.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 585 lines |
| Tag | — |
| `__all__` | — |
| Source | [_openai_sse_stream.py](../../../harness/encre/backends/_openai_sse_stream.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_OpenAISSEStreamMixin`

## Classes

### `_OpenAISSEStreamMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_stream_response` | `async def _stream_response(client: httpx.AsyncClient, headers: dict[str, str], data: dict[str, Any], _extra_kwargs: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Consume an SSE stream and yield parsed events. | INTERNAL |
| `_build_responses_request_data` | `def _build_responses_request_data(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: Any='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, *, compact: bool=False) -> dict[str, Any]` | Build the JSON body for ``POST /responses``; `compact=True` emits only `/responses/compact`-accepted fields and replays scoped native compaction output items verbatim. | INTERNAL |
| `native_compact` | `async def native_compact(messages: list[dict[str, Any]], *, max_tokens: int=4096, tools: list[dict[str, Any]] \| None=None) -> NativeCompaction \| None` | POST `/responses/compact`; keep the returned canonical output window (including the encrypted compaction item) verbatim for replay, or return None on API/shape failure. | PUBLIC |
| `_responses_stream_response` | `async def _responses_stream_response(client: httpx.AsyncClient, headers: dict[str, str], data: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Consume the Responses API SSE stream and yield backend events. | INTERNAL |
| `_responses_non_stream_response` | `async def _responses_non_stream_response(client: httpx.AsyncClient, headers: dict[str, str], data: dict[str, Any]) -> AsyncGenerator[BackendEvent]` | Send one non-streaming Responses request and parse the body. | INTERNAL |
