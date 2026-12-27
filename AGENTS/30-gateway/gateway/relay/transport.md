# `core/encre_agent/gateway/relay/transport.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 234 lines |
| Tag | — |
| `__all__` | — |
| Source | [transport.py](../../../../core/encre_agent/gateway/relay/transport.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RelayTransport` | class | `class RelayTransport` | The transport surface a :class:`encre_agent.gateway.relay.adapter.RelayAdapter` depends on. | PUBLIC |

## Classes

### `RelayTransport` (Protocol)

Visibility: **PUBLIC** · The transport surface a :class:`encre_agent.gateway.relay.adapter.RelayAdapter` depends on.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `connect` | `async def connect() -> bool` | Open the transport and perform the handshake. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close the transport cleanly. | PUBLIC |
| `handshake` | `async def handshake() -> CapabilityDescriptor` | Return the capability descriptor negotiated at connect time. | PUBLIC |
| `set_inbound_handler` | `def set_inbound_handler(handler: Callable[[dict[str, Any]], None]) -> None` | Register the callback for connector-to-gateway ``inbound`` frames. | PUBLIC |
| `set_passthrough_handler` | `def set_passthrough_handler(handler: Callable[[dict[str, Any]], None]) -> None` | Register the callback for ``passthrough_forward`` frames (Class-2/3 | PUBLIC |
| `send_outbound` | `async def send_outbound(action: dict[str, Any], *, platform: str \| None=None) -> dict[str, Any]` | Send an outbound action (``send`` / ``edit`` / ``typing``) and await | PUBLIC |
| `get_chat_info` | `async def get_chat_info(chat_id: str) -> dict[str, Any]` | Proxy a ``get_chat_info`` call to the connector. | PUBLIC |
| `send_interrupt` | `async def send_interrupt(session_key: str, reason: str \| None=None) -> None` | Egress a mid-turn ``/stop`` (``interrupt`` frame) for a session. | PUBLIC |
| `go_idle` | `async def go_idle(timeout_s: float=10.0) -> bool` | Scale-to-zero primitive: emit ``going_idle`` and await | PUBLIC |
| `send_follow_up` | `async def send_follow_up(action: dict[str, Any], *, platform: str \| None=None) -> dict[str, Any]` | Send a token-less ``follow_up`` action (A2 shared-identity capability). | PUBLIC |
| `was_revoked` | `@property def was_revoked() -> bool` | True once the connector closed the socket with 4401 AFTER a prior | PUBLIC |
