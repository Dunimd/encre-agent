# `harness/encre/telemetry/spans.py`

**Purpose** — Event-subscription -> OpenTelemetry span bridge (SPEC I.1).

| Field | Value |
|---|---|
| Package | `harness.encre.telemetry` |
| Size | 206 lines |
| Tag | — |
| `__all__` | TelemetrySpanSubscriber |
| Source | [spans.py](../../../harness/encre/telemetry/spans.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TelemetrySpanSubscriber` | class | `class TelemetrySpanSubscriber` | Translate domain span events into OpenTelemetry SDK spans. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_payload_of`, `_otlp_kind`, `_end_span`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `_TURN_SPAN` | `ContextVar('encre_otel_turn_span', default=None)` |
| `_TURN_CTX` | `ContextVar('encre_otel_turn_ctx', default=None)` |
| `_TURN_START_NS` | `ContextVar('encre_otel_turn_start_ns', default=0)` |

## Classes

### `TelemetrySpanSubscriber`

Visibility: **PUBLIC** · Translate domain span events into OpenTelemetry SDK spans.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(tracer: Any \| None=None) -> None` |  | INTERNAL |
| `_resolve_tracer` | `def _resolve_tracer() -> Any` |  | INTERNAL |
| `attach` | `def attach(bus: Any) -> None` |  | PUBLIC |
| `detach` | `def detach() -> None` |  | PUBLIC |
| `_close_turn_span` | `def _close_turn_span(end_ns: int \| None=None) -> None` |  | INTERNAL |
| `_on_turn_started` | `def _on_turn_started(event: Any) -> None` |  | INTERNAL |
| `_on_turn_ended` | `def _on_turn_ended(event: Any) -> None` |  | INTERNAL |
| `_on_trace_span` | `def _on_trace_span(event: Any) -> None` |  | INTERNAL |

