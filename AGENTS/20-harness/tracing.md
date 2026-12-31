# `harness/encre/tracing.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 356 lines |
| Tag | — |
| `__all__` | — |
| Source | [tracing.py](../../harness/encre/tracing.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `setup_tracing` | function | `def setup_tracing(enabled: bool=False, service_name: str='encre', endpoint: str='') -> None` | Configure the global tracer singleton. | PUBLIC |
| `maybe_get_tracer` | function | `def maybe_get_tracer() -> _RealTracer \| _NoOpTracer` | Return the global tracer (no-op if tracing is disabled or | PUBLIC |
| `begin_turn_trace` | function | `def begin_turn_trace(session_id: str, turn: int) -> None` | Open the turn-level parent span and set the correlation context. | PUBLIC |
| `end_turn_trace` | function | `def end_turn_trace() -> None` | Close the current turn span and clear the correlation context. | PUBLIC |
| `trace_tool_call` | function | `def trace_tool_call(tracer: Any, tool_name: str, tool_args: dict[str, Any]) -> Any` | Start a span for a single tool execution. | PUBLIC |
| `trace_llm_call` | function | `def trace_llm_call(tracer: Any, model: str, prompt_preview: str) -> Any` | Start a span for an LLM backend call. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_NoOpSpan`, `_NoOpTracer`, `_RealTracer`, `_turn_context_kwargs`

## Module constants

| Name | Value |
|---|---|
| `_OTEL_AVAILABLE` | `True` |

## Classes

### `_NoOpSpan`

Visibility: **INTERNAL** · Context manager that does nothing -- drops all attributes and events.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__enter__` | `def __enter__() -> _NoOpSpan` |  | PUBLIC |
| `__exit__` | `def __exit__(*args: Any) -> None` |  | PUBLIC |
| `set_attribute` | `def set_attribute(key: str, value: Any) -> None` |  | PUBLIC |
| `set_attributes` | `def set_attributes(attrs: dict[str, Any]) -> None` |  | PUBLIC |
| `add_event` | `def add_event(name: str, attributes: dict[str, Any] \| None=None) -> None` |  | PUBLIC |
| `set_status` | `def set_status(status: Any) -> None` |  | PUBLIC |
| `record_exception` | `def record_exception(exc: Exception) -> None` |  | PUBLIC |
| `end` | `def end() -> None` |  | PUBLIC |

### `_NoOpTracer`

Visibility: **INTERNAL** · Tracer that returns ``_NoOpSpan`` for every call.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `start_span` | `def start_span(*_args: Any, **_kwargs: Any) -> _NoOpSpan` |  | PUBLIC |
| `start_as_current_span` | `def start_as_current_span(*_args: Any, **_kwargs: Any) -> _NoOpSpan` |  | PUBLIC |
| `start_span_cm` | `@contextmanager def start_span_cm(_name: str, **_kwargs: Any) -> Generator[_NoOpSpan]` |  | PUBLIC |

### `_RealTracer`

Visibility: **INTERNAL** · Thin wrapper around an OTel ``Tracer``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(service_name: str='encre', endpoint: str='') -> None` |  | PUBLIC |
| `start_span` | `def start_span(name: str, **kwargs: Any) -> Any` |  | PUBLIC |
| `start_span_cm` | `@contextmanager def start_span_cm(name: str, **kwargs: Any) -> Generator[Any]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `setup_tracing` | `def setup_tracing(enabled: bool=False, service_name: str='encre', endpoint: str='') -> None` | Configure the global tracer singleton. | PUBLIC |
| `maybe_get_tracer` | `def maybe_get_tracer() -> _RealTracer \| _NoOpTracer` | Return the global tracer (no-op if tracing is disabled or | PUBLIC |
| `begin_turn_trace` | `def begin_turn_trace(session_id: str, turn: int) -> None` | Open the turn-level parent span and set the correlation context. | PUBLIC |
| `end_turn_trace` | `def end_turn_trace() -> None` | Close the current turn span and clear the correlation context. | PUBLIC |
| `trace_tool_call` | `def trace_tool_call(tracer: Any, tool_name: str, tool_args: dict[str, Any]) -> Any` | Start a span for a single tool execution. | PUBLIC |
| `trace_llm_call` | `def trace_llm_call(tracer: Any, model: str, prompt_preview: str) -> Any` | Start a span for an LLM backend call. | PUBLIC |

## Core hardening (2026-12-27)

- OpenTelemetry (`opentelemetry-api` / `-sdk` / `-exporter-otlp-proto-http`) is a declared harness dependency imported directly (no try/except fallback); the OTLP/HTTP exporter attaches whenever an endpoint is configured.
