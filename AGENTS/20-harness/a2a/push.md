# `harness/encre/a2a/push.py`

**Purpose** — Push-notification delivery for A2A task state transitions.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 79 lines |
| Tag | — |
| `__all__` | PushSender, send_push_notification |
| Source | [push.py](../../../harness/encre/a2a/push.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PushSender` | type alias | `Callable[[PushNotificationConfig, dict[str, Any]], Awaitable[None]]` | Injectable async push delivery callable. | PUBLIC |
| `send_push_notification` | function | `async def send_push_notification(config, payload, *, http_client=None, timeout=10.0)` | POST a task payload to a configured webhook using bearer token and custom auth header. | PUBLIC |

## Notes

- Default delivery goes through `encre.capabilities.net.request`; injected `push_http_client` is supported for tests/embedders.
- Delivery failures are logged by `server.py` and never fail the task.