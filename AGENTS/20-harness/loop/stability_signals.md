# `harness/encre/loop/stability_signals.py`

**Purpose** — Split-out implementation module `stability_signals` (re-exported by its former host module).

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 545 lines |
| `__all__` | — |
| Source | [stability_signals.py](../../../harness/encre/loop/stability_signals.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `repair_messages` | function | `def repair_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Repair message list before sending to the API.  Fixes: |
| `is_empty_response` | function | `def is_empty_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the model returned no usable content. |
| `build_empty_retry_message` | function | `def build_empty_retry_message(retry_count: int) -> str` | Build the retry message for empty responses. |
| `is_stub_response` | function | `def is_stub_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str], prompt: str='') -> bool` | Return True if the model returned a suspiciously brief text-only response.  A stub has: |
| `build_stub_retry_message` | function | `def build_stub_retry_message(retry_count: int) -> str` | Build a nudge that tells the model to actually do the work.  Unlike :func:`build_empty_retry_message` (for truly empty responses), |
| `is_deliberation_loop` | function | `def is_deliberation_loop(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the response is a long uncommitted deliberation monologue.  A deliberation loop has: |
| `build_deliberation_retry_message` | function | `def build_deliberation_retry_message(retry_count: int) -> str` | Build a nudge that forces the model out of a deliberation loop.  The failure being corrected is endless internal re-planning: the model |
| `is_truncated_tool_call` | function | `def is_truncated_tool_call(tool_call_buffers: dict[int, dict[str, Any]]) -> bool` | Return True if any tool call has truncated/invalid JSON arguments. |
| `build_truncated_retry_message` | function | `def build_truncated_retry_message(tool_name: str, args_preview: str) -> str` | Build the retry message for truncated tool calls. |
| `should_post_tool_compact` | function | `def should_post_tool_compact(messages: list[dict[str, Any]], context_window: int, max_tokens: int, extra_tokens: int=0) -> bool` | Return True if context should be compressed after tool execution.  Delegates to the ONE canonical trigger (:func:`compact_trigger_tokens` |
