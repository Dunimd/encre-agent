# `core/encre_agent/gateway/stream_consumer.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 399 lines |
| Tag | — |
| `__all__` | — |
| Source | [stream_consumer.py](../../../core/encre_agent/gateway/stream_consumer.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StreamConsumerConfig` | class | `class StreamConsumerConfig` | Runtime configuration for a single stream consumer instance. | PUBLIC |
| `GatewayStreamConsumer` | class | `class GatewayStreamConsumer` | Bridges agent stream events to platform-specific progressive delivery. | PUBLIC |

## Classes

### `StreamConsumerConfig`

Visibility: **PUBLIC** · Runtime configuration for a single stream consumer instance.

| Field | Type | Default |
|---|---|---|
| `edit_interval` | `float` | `DEFAULT_STREAMING_EDIT_INTERVAL` |
| `buffer_threshold` | `int` | `DEFAULT_STREAMING_BUFFER_THRESHOLD` |
| `cursor` | `str` | `DEFAULT_STREAMING_CURSOR` |
| `buffer_only` | `bool` | `False` |

### `GatewayStreamConsumer`

Visibility: **PUBLIC** · Bridges agent stream events to platform-specific progressive delivery.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(adapter: BasePlatformAdapter, chat_id: str, config: Optional[StreamConsumerConfig]=None, reply_to: Optional[str]=None, metadata: Optional[dict[str, Any]]=None) -> None` | Bind one consumer to one chat and initialise the streaming state to "not started". | PUBLIC |
| `accumulated_text` | `@property def accumulated_text() -> str` | Return the full text accumulated in the buffer so far. | PUBLIC |
| `feed` | `async def feed(event: AgentEvent) -> None` | Feed a raw agent event into the consumer. | PUBLIC |
| `finalize` | `async def finalize() -> str` | Finalize the stream and deliver the complete response. | PUBLIC |
| `_maybe_progressive_edit` | `async def _maybe_progressive_edit() -> None` | Push a throttled progressive edit of the preview message if due. | INTERNAL |
