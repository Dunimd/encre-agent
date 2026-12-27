# `harness/encre/a2a/client.py`

**Purpose** — Async A2A JSON-RPC client with SSE streaming, resubscribe, push config and auth.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 488 lines |
| Tag | — |
| `__all__` | A2AClient, A2AError, A2ARPCError |
| Source | [client.py](../../../harness/encre/a2a/client.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `A2AError` | class | `class A2AError(RuntimeError)` | Base error raised by the A2A client. | PUBLIC |
| `A2ARPCError` | class | `class A2ARPCError(A2AError)` | Raised when the server returns a JSON-RPC error object. | PUBLIC |
| `A2AClient` | class | `class A2AClient(base_url, *, http_client=None, timeout=30.0, auth=None)` | Async A2A client over the net seam or an injected async HTTP client. | PUBLIC |

## A2AClient methods

`get_agent_card`, `get_authenticated_extended_card`, `send_message` (text or structured `parts`, blocking/non-blocking, metadata, push config), `stream_message`, `resubscribe(task_id, last_event_id=...)`, `get_task`, `cancel_task`, `set_push_notification_config`, `get_push_notification_config`, `list_push_notification_configs`, `delete_push_notification_config`, `send_and_wait`, `aclose`.

## Notes

- `auth` reuses the shared MCP bearer/OAuth2 `client_credentials` token provider; on HTTP 401 it invalidates and retries once.
- Tracks `last_context_id`, `last_task_id` and `last_event_id` for continuation/resubscribe.
