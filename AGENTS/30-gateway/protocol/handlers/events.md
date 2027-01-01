# `core/encre_agent/protocol/handlers/events.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 462 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [events.py](../../../../core/encre_agent/protocol/handlers/events.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EventDispatchMixin` | class | `class EventDispatchMixin` | Turns typed agent events into server frames plus their server side effects. | PUBLIC |

## Classes

### `EventDispatchMixin`

Visibility: **PUBLIC** · Turns typed agent events into server frames plus their server side effects.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `push_context_usage` | `async def push_context_usage(ws: Any, info: Any, breakdown: dict[str, Any] \| None=None) -> None` | Emit one ``context_usage`` frame for a session. | PUBLIC |
| `_dispatch_event` | `async def _dispatch_event(ws, _info, event: Any) -> None` | Project one agent event into a server frame and apply its side effects. Its `agent_state` mirror now carries `session_state` (from `SessionManager`) so the renderer can sync busy/running state; streaming text pushes a throttled (≤1/s) live `context_usage` refresh. | INTERNAL |
| `_session_snapshot` | `@staticmethod def _session_snapshot(session: Any, *, renderer: bool) -> SessionSnapshot \| None` | Collect the session extras that a snapshot-bearing frame carries. | INTERNAL |
| `context_usage_payload` | `def context_usage_payload(info: Any, breakdown: dict[str, Any] \| None=None) -> dict[str, Any] \| None` | Build the one canonical ``context_usage`` payload for a session. | PUBLIC |
| `prompt_cache_payload` | `@staticmethod def prompt_cache_payload(info: Any) -> dict[str, Any] \| None` | Return a copy of the persisted `session.metadata["prompt_cache"]` report for `session_ready` hydration. | PUBLIC |
