# `harness/encre/events/port.py`
| `_bus` | `EventSourcedBus` | `` |
| `_session_id` | `str` | `` |

**Purpose** — ``EventPort`` adapter over the append-only event backbone.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 98 lines |
| Tag | — |
| `__all__` | BusEventPort |
| Source | [port.py](../../../harness/encre/events/port.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BusEventPort` | class | `class BusEventPort` | Append envelopes to one :class:`EventSourcedBus`. | EXPOSED |

## Classes

### `BusEventPort`

Visibility: **EXPOSED** · Append envelopes to one :class:`EventSourcedBus`. Structurally satisfies `encre.contracts.ports.EventPort`; the kernel publishes through this adapter and never imports the bus.

| Field | Type | Default |
|---|---|---|

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(bus: EventSourcedBus, *, session_id: str='') -> None` |  | PUBLIC |
| `bus` | `@property def bus() -> EventSourcedBus` | The backing bus (read-only access for wiring and diagnostics). | PUBLIC |
| `publish` | `def publish(envelope: EventEnvelope) -> None` | Append ``envelope`` to the backbone. | PUBLIC |
| `set_session_id` | `def set_session_id(session_id: str) -> None` | Update the default session id (e.g. after a session rebind). | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | Return a small liveness record for diagnostics. | PUBLIC |
