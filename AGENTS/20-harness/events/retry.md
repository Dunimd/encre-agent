# `harness/encre/events/retry.py`

**Purpose** — Canonical retry observation published on the unified event stream.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 104 lines |
| `__all__` | KIND_RETRY, RetryObservation |
| Source | [retry.py](../../../harness/encre/events/retry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RetryObservation` | class | `class RetryObservation` | One retry announcement, shared by the wire projection and telemetry. | PUBLIC |
| `KIND_RETRY` | constant | `"retry"` | Event kind published on the backbone for every retry announcement. | PUBLIC |

## Classes

### `RetryObservation`

Visibility: **PUBLIC** · One retry announcement, shared by the wire projection and telemetry.

| Field | Type | Default |
|---|---|---|
| `scope` | `str` | `'request'` |
| `attempt` | `int` | `1` |
| `max_attempts` | `int` | `0` |
| `delay_ms` | `int` | `0` |
| `message` | `str` | `''` |
| `status_code` | `int` | `0` |
| `error_class` | `str` | `''` |
| `error_type` | `str` | `''` |
| `error_detail` | `str` | `''` |
| `delay_s` | `float` | `0.0` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_payload` | `def to_payload() -> dict[str, Any]` | Return the JSON-native payload published on the event backbone. | PUBLIC |

## Projections

- The `AgentEvent` union and `encre.events.wire` project this class directly.
- `encre.telemetry` re-exports this class; `TelemetrySubscriber` records it
  from the bus `retry` event.
- `encre.backends.retry.RetryEvent` remains the transport-layer trigger that the
  loop converts into an observation.

## Flagship hardening (2026-12-27)

- Canonical definition moved to `encre.utils.types` (`KIND_RETRY`, `RetryObservation`) to break the `events <-> utils` package cycle; this module re-exports both names for compatibility and identity is shared (`encre.events.RetryObservation is encre.utils.types.RetryObservation`).
