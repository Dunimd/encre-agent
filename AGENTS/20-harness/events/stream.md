# `harness/encre/events/stream.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 358 lines |
| Tag | — |
| `__all__` | — |
| Source | [stream.py](../../../harness/encre/events/stream.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EventStream` | class | `class EventStream` | Typed publish/subscribe event stream projected over the backbone. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_LIFECYCLE_TYPES`, `_event_kind`, `_Subscription`

## Module constants

| Name | Value |
|---|---|
| `T` | `TypeVar('T')` |
| `_LIFECYCLE_TYPES` | `(SessionStarted, SessionEnded, TurnStarted, TurnEnded, CheckpointCreated, UserMessagePersisted, ConfigReloaded)` |

## Classes

### `_Subscription` (Generic[T])

Visibility: **INTERNAL** · A single subscriber view over an :class:`EventStream`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(stream: EventStream[T]) -> None` |  | PUBLIC |
| `_deliver` | `def _deliver(event: T) -> bool` | Enqueue ``event``; return ``False`` when the queue is full. | INTERNAL |
| `_seal` | `def _seal() -> None` | Enqueue the end-of-stream sentinel (drop-oldest if full). | INTERNAL |
| `__aiter__` | `def __aiter__() -> _Subscription[T]` |  | PUBLIC |
| `__anext__` | `async def __anext__() -> T` |  | PUBLIC |

### `EventStream` (Generic[T])

Visibility: **PUBLIC** · Typed publish/subscribe event stream projected over the backbone.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str='events', buffer_size: int=4096, *, bus: EventSourcedBus \| None=None, session_id: str='') -> None` |  | PUBLIC |
| `closed` | `@property def closed() -> bool` | Whether :meth:`close` has been called. | PUBLIC |
| `subscriber_count` | `@property def subscriber_count() -> int` | Number of active subscriptions (diagnostics). | PUBLIC |
| `_on_backbone` | `def _on_backbone(ledger_event: LedgerEvent) -> None` | Project a backbone event back to this stream's subscribers. | INTERNAL |
| `_fanout` | `def _fanout(event: T) -> bool` | Deliver ``event`` to every subscriber without blocking. | INTERNAL |
| `add_tap` | `def add_tap(callback: Callable[[T], None]) -> Callable[[], None]` | Register a synchronous inline observer (tap). | PUBLIC |
| `publish` | `def publish(event: T) -> bool` | Publish ``event`` through the backbone (or fan out directly). | PUBLIC |
| `subscribe` | `def subscribe() -> _Subscription[T]` | Open a new subscription (async iterator over events). | PUBLIC |
| `unsubscribe` | `def unsubscribe(sub: _Subscription[T]) -> None` | Remove a subscription so it no longer receives events. | PUBLIC |
| `close` | `async def close() -> None` | Close the stream, detach from the backbone and seal subscriptions. | PUBLIC |

