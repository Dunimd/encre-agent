# `core/encre_agent/gateway/ws_bridge/protocol.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.ws_bridge` |
| Size | 445 lines |
| Tag | — |
| `__all__` | — |
| Source | [protocol.py](../../../../core/encre_agent/gateway/ws_bridge/protocol.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GatewayOp` | class | `class GatewayOp` | Opcodes of the gateway bridge wire protocol. | PUBLIC |
| `GatewayMessage` | class | `class GatewayMessage` | One envelope exchanged over the bridge WebSocket. | PUBLIC |

## Classes

### `GatewayOp` (enum.Enum)

Visibility: **PUBLIC** · Opcodes of the gateway bridge wire protocol.

### `GatewayMessage`

Visibility: **PUBLIC** · One envelope exchanged over the bridge WebSocket.

| Field | Type | Default |
|---|---|---|
| `op` | `GatewayOp` | `` |
| `data` | `dict[str, Any]` | `field(default_factory=dict)` |
| `seq` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize to the wire dictionary form. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(raw: dict[str, Any]) -> 'GatewayMessage'` | Reconstruct a message from one decoded JSON object. | PUBLIC |
| `hello` | `@staticmethod def hello(adapter_name: str) -> 'GatewayMessage'` | Build the HELLO frame that opens a bridge connection. | PUBLIC |
| `heartbeat` | `@staticmethod def heartbeat() -> 'GatewayMessage'` | Build an empty HEARTBEAT ping. | PUBLIC |
| `heartbeat_ack` | `@staticmethod def heartbeat_ack() -> 'GatewayMessage'` | Build the reply to a received HEARTBEAT. | PUBLIC |
| `submit` | `@staticmethod def submit(prompt: str, session_id: str \| None=None, system_prompt: str \| None=None, source: dict[str, Any] \| None=None, request_id: str \| None=None) -> 'GatewayMessage'` | Build a one-shot SUBMIT request. | PUBLIC |
| `submit_stream` | `@staticmethod def submit_stream(prompt: str, session_id: str \| None=None, system_prompt: str \| None=None, source: dict[str, Any] \| None=None, request_id: str \| None=None) -> 'GatewayMessage'` | Build a SUBMIT_STREAM request expecting streamed replies. | PUBLIC |
| `text_delta` | `@staticmethod def text_delta(text: str, msg_id: str='', session_id: str='', request_id: str='') -> 'GatewayMessage'` | Build a TEXT_DELTA frame carrying one incremental text chunk. | PUBLIC |
| `tool_result` | `@staticmethod def tool_result(tool_id: str, content: str, is_error: bool=False, request_id: str='') -> 'GatewayMessage'` | Build a TOOL_RESULT frame reporting one tool's output. | PUBLIC |
| `finish` | `@staticmethod def finish(reason: str='done', usage: dict[str, Any] \| None=None, error: str='', request_id: str='', context_usage: dict[str, Any] \| None=None) -> 'GatewayMessage'` | Build a terminal FINISH frame ending one request. | PUBLIC |
| `error` | `@staticmethod def error(message: str, request_id: str='') -> 'GatewayMessage'` | Build a terminal ERROR frame describing a failure. | PUBLIC |
| `adapter_info` | `@staticmethod def adapter_info(name: str, status: str, capabilities: list[str] \| None=None) -> 'GatewayMessage'` | Build an ADAPTER_INFO frame describing an adapter's state. | PUBLIC |
| `cancel` | `@staticmethod def cancel(session_id: str) -> 'GatewayMessage'` | Build a CANCEL frame aborting one in-flight session. | PUBLIC |
